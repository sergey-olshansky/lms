<template>
	<div
		v-if="state !== 'hidden'"
		class="flex flex-wrap items-center gap-2"
		:class="assignment ? 'hw-small' : 'my-3 text-sm'"
		aria-live="polite"
	>
		<span
			v-if="sending || state === 'running'"
			class="inline-flex items-center gap-2 text-ink-blue-6"
		>
			<span
				class="lucide-loader-circle size-4 animate-spin"
				aria-hidden="true"
			/>
			{{ sending ? 'Добавляем в очередь…' : 'Идёт автоматическая проверка' }}
		</span>
		<template v-else-if="state === 'error'">
			<span>Не удалось получить статус проверки.</span>
			<button type="button" class="underline" @click="load()">
				Обновить статус
			</button>
		</template>
		<template v-else>
			<button v-if="assignment && state !== 'unchanged'" type="button" class="hw-link"
				:disabled="disabled || state !== 'ready'" @click="load(true)">Автопроверка</button>
			<AutomaticCheckButton
				v-if="!assignment && state !== 'unchanged'"
				:disabled="disabled || state !== 'ready'"
				@click="load(true)"
			/>
			<span v-if="message" class="font-medium text-ink-gray-8">{{
				message
			}}</span>
			<span v-if="!assignment || state !== 'unchanged' || !message" class="text-ink-gray-6">
				{{
					state === 'unchanged' && !message ? 'Проверка уже запрошена. ' : ''
				}}Повторно — после добавления нового решения, не чаще раза в 15 минут.
				<span v-if="minutes">До следующей проверки {{ minutes }} мин.</span>
			</span>
		</template>
	</div>
</template>
<script setup lang="ts">
import AutomaticCheckButton from './AutomaticCheckButton.vue'
import { call } from 'frappe-ui'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'

const props = defineProps<{
	assignment?: string
	submission?: string
	revision?: string
	disabled?: boolean
}>()
const emit = defineEmits(['updated'])
const state = ref('hidden')
const message = ref('')
const sending = ref(false)
const remaining = ref(0)
const minutes = computed(() => Math.ceil(remaining.value / 60))
let timer: ReturnType<typeof setTimeout>
let request = 0

async function load(start = false) {
	if (sending.value || (start && (props.disabled || state.value !== 'ready')))
		return
	const id = ++request
	clearTimeout(timer)
	sending.value = start
	try {
		const data = await call(
			'lms.lms.quiz_ai.learner.' + (start ? 'start' : 'status'),
			props.assignment
				? { assignment: props.assignment }
				: { submission: props.submission },
		)
		if (request !== id) return
		const finished = state.value === 'running' && data.state !== 'running'
		state.value = data.state
		message.value = data.message || ''
		remaining.value = data.retry_after || 0
		if (data.state === 'running') timer = setTimeout(() => load(), 4000)
		else if (remaining.value) countdown(Date.now() + remaining.value * 1000)
		if (finished || (props.submission && data.started)) emit('updated')
	} catch {
		if (request === id) state.value = 'error'
	} finally {
		if (request === id) sending.value = false
	}
}

function countdown(until: number) {
	const delay = Math.min(60000, remaining.value * 1000)
	timer = setTimeout(() => {
		remaining.value = Math.max(0, Math.ceil((until - Date.now()) / 1000))
		if (remaining.value) countdown(until)
		else if (state.value === 'cooldown') load()
	}, delay)
}

function refresh() {
	load()
}
watch(() => props.revision, refresh)
onMounted(() => {
	refresh()
	window.addEventListener('focus', refresh)
})
onUnmounted(() => {
	request++
	clearTimeout(timer)
	window.removeEventListener('focus', refresh)
})
</script>
