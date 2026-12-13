<template>
	<section class="space-y-4">
		<GraderPanel ref="panel" :assignment="assignment" @updated="changed">
			<button
				v-if="data?.has_report"
				class="inline-flex items-center gap-1.5 font-medium text-ink-teal-7 hover:underline"
				type="button"
				@click="download"
			>
				<span class="lucide-download size-4" /> Скачать проверку
			</button>
		</GraderPanel>
		<p v-if="error" class="text-sm text-ink-red-5" role="alert">
			{{ error }} <button class="underline" @click="load">Обновить</button>
		</p>
		<div
			v-for="test in tests"
			:key="test.quiz"
			class="space-y-3 border-t border-outline-gray-2 pt-4"
		>
			<div class="flex flex-wrap items-center justify-between gap-2">
				<router-link
					v-if="test.current"
					:to="{
						name: 'QuizSubmission',
						params: { submission: test.current.name },
						query: { hw: assignment },
					}"
					class="inline-flex min-w-0 items-center gap-1 font-semibold text-ink-gray-9 hover:text-ink-teal-7"
				>
					{{ test.title }} <span class="lucide-chevron-right size-4 shrink-0" />
				</router-link>
				<span v-else class="font-semibold">{{ test.title }}</span>
				<div
					v-if="test.current"
					class="flex flex-wrap items-center gap-2 text-sm"
				>
					<select
						v-if="test.attempts.length > 1"
						v-model="selected[test.quiz]"
						class="rounded-5 border-0 bg-surface-gray-1 py-1 text-sm"
						aria-label="Попытка"
					>
						<option v-for="a in test.attempts" :key="a.name" :value="a.name">
							Попытка {{ a.attempt_number }}{{ a.best ? ' · лучшая' : '' }}
						</option>
					</select>
					<span
						v-if="test.current.items.some((i) => i.status === 'pending')"
						class="text-ink-blue-6"
						>Проверяется</span
					>
					<button
						v-else-if="test.current.can_finish"
						class="font-medium text-ink-teal-7 hover:underline"
						:disabled="saving"
						@click="finish(test.current)"
					>
						Завершить проверку
					</button>
					<span
						v-else-if="
							test.current.pending &&
							test.current.items.some((i) => i.status === 'manual')
						"
						class="text-ink-orange-6"
						>Нужна проверка</span
					>
					<span v-else-if="test.current.pending" class="text-ink-gray-6"
						>Без оценки</span
					>
					<b
						v-if="
							!test.current.pending ||
							test.current.items.some((i) => i.marks != null)
						"
						class="tabular-nums"
						>{{ test.current.score }} / {{ test.current.total }}</b
					>
				</div>
				<span v-else class="text-sm text-ink-gray-5">Нет попытки</span>
			</div>
			<SolutionStrip
				v-if="test.current"
				:key="test.current.name"
				:items="test.current.items"
				:files="test.current.files"
				:submission="test.current.name"
				@saved="changed"
			/>
		</div>
		<div
			v-if="data?.loose.length"
			class="space-y-3 border-t border-outline-gray-2 pt-4"
		>
			<h3 class="font-semibold text-ink-gray-9">Решения домашней работы</h3>
			<SolutionStrip :items="data.loose" />
		</div>
	</section>
</template>

<script setup>
import { call } from 'frappe-ui'
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { downloadViaAnchor } from '@/utils/download'
import GraderPanel from './Assessment/GraderPanel.vue'
import SolutionStrip from './Assessment/SolutionStrip.vue'

const props = defineProps({ assignment: String, live: Boolean })
const emit = defineEmits(['updated'])
const selected = ref({})
const data = ref()
const saving = ref(false)
const panel = ref()
const error = ref('')
const tests = computed(() =>
	(data.value?.tests || []).map((test) => ({
		...test,
		current:
			test.attempts.find((a) => a.name === selected.value[test.quiz]) ||
			test.attempts[0],
	})),
)
let revision = 0
let timer
async function load() {
	const request = ++revision
	try {
		const next = await call('lms.lms.quiz_ai.homework.review', {
			assignment: props.assignment,
		})
		if (request !== revision) return
		error.value = ''
		data.value = next
		for (const test of next.tests) {
			if (!test.attempts.some((a) => a.name === selected.value[test.quiz]))
				selected.value[test.quiz] = (
					test.attempts.find((a) => a.pending) || test.attempts[0]
				)?.name
		}
	} catch {
		error.value = 'Не удалось загрузить решения.'
	}
}
function changed() {
	load()
	emit('updated')
}
async function finish(attempt) {
	saving.value = true
	try {
		await call(
			'lms.lms.doctype.lms_quiz_submission.lms_quiz_submission.finalize_submission_review',
			{ submission: attempt.name },
		)
		changed()
	} catch {
		error.value = 'Не удалось завершить проверку.'
	} finally {
		saving.value = false
	}
}
function download() {
	downloadViaAnchor(
		'/api/method/lms.lms.quiz_ai.homework.download?assignment=' +
			encodeURIComponent(props.assignment),
	)
}
onMounted(() => {
	load()
	if (props.live)
		timer = setInterval(() => {
			if (!document.hidden) {
				load()
				panel.value?.load()
			}
		}, 20000)
})
onUnmounted(() => {
	revision++
	clearInterval(timer)
})
</script>
