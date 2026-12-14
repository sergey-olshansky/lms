<template>
	<section class="my-3 space-y-3 rounded-6 border border-outline-gray-2 p-4" aria-live="polite">
		<div class="flex flex-wrap items-center justify-between gap-2 text-sm font-medium">
			<span v-if="offline">Работа сдана. Статус проверки недоступен.</span>
			<span v-else-if="!state">Загружаем результат…</span>
			<span v-else-if="pending" class="inline-flex items-center gap-2">
				<span class="lucide-loader-circle size-4 animate-spin" aria-hidden="true" />
				{{ state.stage === 'queued' || state.stage === 'ready' ? 'Тест в очереди на проверку' : 'Тест проверяется · до 10 минут' }}
			</span>
			<span v-else>{{ state.review_status === 'final' ? 'Проверка завершена' : 'Работа сдана' }}</span>
			<strong v-if="state">{{ state.score }} из {{ state.score_out_of }} баллов</strong>
		</div>
		<template v-if="state">
			<progress class="w-full accent-[var(--ink-green-4)]" aria-label="Проверено заданий" :value="done" :max="state.rows.length || 1" />
			<p class="text-sm text-ink-gray-6">Проверено {{ done }} из {{ state.rows.length }}</p>
			<p v-if="manual" class="rounded-5 bg-surface-orange-1 p-3 text-p-sm text-ink-orange-6">
				Работа сдана. Балл предварительный. Учитель должен проверить задания {{ manual }}.
			</p>
			<LearnerCheck v-if="state.learner_check && !pending" :key="submission"
				:submission="submission" @updated="retry++" />
			<div class="grid grid-cols-1 gap-1 sm:grid-cols-2 lg:grid-cols-3">
				<div v-for="(row, i) in state.rows" :key="i" class="flex items-center gap-2 rounded-4 bg-surface-gray-1 px-2 py-1.5 text-sm">
					<b>№ {{ row.number }}</b>
					<template v-if="row.status === 'pending'">
						<span class="lucide-loader-circle size-4 animate-spin" aria-hidden="true" /> Проверяется
					</template>
					<span v-else-if="row.status === 'manual'" class="text-ink-orange-6">Нужен учитель</span>
					<template v-else>
						<span v-if="row.status === 'accepted'" class="text-ink-green-5">Зачтено</span>
						<span v-if="row.status === 'rejected'" class="text-ink-red-5">Не зачтено</span>
						<span v-if="row.status === 'reviewed'">Учитель</span>
						<span v-if="row.status === 'auto'">Автоматически</span>
						<span class="ms-auto">{{ row.marks }} / {{ row.total }}</span>
					</template>
				</div>
			</div>
		</template>
		<button v-if="offline" class="underline" @click="retry++">Обновить статус</button>
		<p v-if="error && !offline" class="text-sm text-ink-orange-6">Работа сохранена. Не удалось обновить результат. Повторяем запрос.</p>
	</section>
</template>

<script setup lang="ts">
import LearnerCheck from './LearnerCheck.vue'
import { call } from 'frappe-ui'
import { computed, ref, watch } from 'vue'
import type { GradingSnapshot } from '@/types/quiz'

const props = defineProps<{ submission: string; initial?: GradingSnapshot; refresh?: number }>()
const emit = defineEmits<{ update: [state: GradingSnapshot] }>()
const state = ref<GradingSnapshot>()
const error = ref(false)
const offline = ref(false)
const pending = computed(() => state.value?.rows.some(r => r.status === 'pending'))
const manual = computed(() => state.value?.rows.filter(r => r.status === 'manual').map(r => r.number).join(', '))
const done = computed(() => state.value?.rows.filter(r => !['manual','pending'].includes(r.status)).length || 0)
const retry = ref(0)
watch(() => [props.submission, props.refresh, retry.value], (_, __, cleanup) => {
	const submission = props.submission
	state.value = retry.value ? undefined : props.initial
	offline.value = false
	error.value = false
	let disposed = false
	const deadline = Date.now() + 600000
	let timer: ReturnType<typeof setTimeout>
	cleanup(() => { disposed = true; clearTimeout(timer) })
	async function poll() {
		try {
			const result = await call('lms.lms.quiz_ai.grading.status', { submission })
			if (disposed || result.submission !== submission) return
			state.value = result
			error.value = false
			emit('update', result)
		} catch {
			error.value = true
		}
		if (disposed) return
		if (Date.now() >= deadline && error.value) {
			offline.value = true
			state.value = undefined
			return
		}
		if (pending.value || error.value) timer = setTimeout(poll, 3000)
	}
	if (!state.value || pending.value) poll()
}, { immediate: true })
</script>
