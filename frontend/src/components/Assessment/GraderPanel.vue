<template>
	<section v-if="data?.enabled || error" class="my-4 space-y-3 text-sm">
		<div
			v-if="data?.enabled"
			class="flex flex-wrap items-center gap-x-4 gap-y-2"
		>
			<button
				v-if="available && !running"
				type="button"
				class="grade-action inline-flex min-h-8 items-center gap-2 rounded-5 px-3 py-2 font-medium disabled:opacity-50"
				:disabled="sending || disabled"
				@click="start"
			>
				<span class="lucide-sparkles size-4" aria-hidden="true" />
				{{
					sending
						? 'Добавляем в очередь…'
						: assignment
							? 'Проверить всё с ИИ'
							: 'Проверить этот тест с ИИ'
				}}
			</button>
			<span
				v-if="running"
				role="status"
				class="inline-flex items-center gap-2 font-medium text-ink-blue-6"
			>
				<span
					class="lucide-loader-circle size-4 animate-spin"
					aria-hidden="true"
				/>
				{{ progress }}
			</span>
			<span
				v-if="!available && !running && data.last_state === 'done'"
				class="font-medium text-ink-gray-7"
			>
				Проверка ИИ завершена
			</span>
			<slot v-if="!running" />
			<button
				type="button"
				class="inline-flex items-center gap-1.5 text-ink-gray-6 hover:underline"
				:aria-expanded="expanded"
				@click="toggle"
			>
				<span class="lucide-list-ordered size-4" aria-hidden="true" />
				Очередь
				<span v-if="data.occupied" class="rounded-4 bg-surface-gray-2 px-1.5"
					>{{ data.occupied }}/10</span
				>
				<span
					:class="expanded ? 'lucide-chevron-up' : 'lucide-chevron-down'"
					class="size-3"
					aria-hidden="true"
				/>
			</button>
		</div>
		<p v-if="error" role="alert" class="text-ink-orange-6">
			{{ error }} <button class="underline" @click="load">Обновить</button>
		</p>
		<p v-if="data?.last_state === 'timeout'" role="status">
			Время истекло. Проверьте оставшиеся задания вручную.
		</p>
		<p v-if="data?.last_state === 'failed'" role="status">
			ИИ не смог завершить проверку. Проверьте файлы и повторите запуск.
		</p>
		<div
			v-if="expanded && data"
			class="space-y-2 rounded-6 border border-outline-gray-2 p-3"
		>
			<p class="font-medium">Занято {{ data.occupied }} из 10 мест</p>
			<p v-if="!data.items.length" class="text-ink-gray-6">
				Ваших работ в очереди нет.
			</p>
			<router-link
				v-for="item in data.items"
				:key="item.submission || item.assignment"
				class="flex flex-wrap justify-between gap-2 rounded-4 bg-surface-gray-1 p-3 hover:underline"
				:to="
					item.submission
						? {
								name: 'QuizSubmission',
								params: { submission: item.submission },
							}
						: {
								name: 'HomeworkDetail',
								params: { assignmentID: item.assignment },
							}
				"
			>
				<span>{{ item.student }} · {{ item.title }}</span>
				<span>{{ describe(item) }}</span>
			</router-link>
		</div>
	</section>
</template>

<script setup>
import { call } from 'frappe-ui'
import { computed, onMounted, onUnmounted, ref } from 'vue'

const props = defineProps({
	assignment: String,
	submission: String,
	disabled: Boolean,
})
const emit = defineEmits(['updated', 'report'])
const stages = {
	homework: 'Проверка домашней работы',
	queued: 'В очереди',
	ready: 'В очереди на оценку',
	extracting: 'Разбор условий',
	reading: 'Распознавание решений',
	matching: 'Сопоставление',
	checking: 'Проверка ответов',
}
const data = ref()
const expanded = ref(false)
const sending = ref(false)
const error = ref('')
const available = computed(
	() =>
		data.value?.choices?.some((a) => !a.busy) ||
		(props.assignment && data.value?.shared_count),
)
const tests = computed(
	() => data.value?.choices?.filter((a) => a.busy).length || 0,
)
const work = computed(
	() =>
		props.assignment &&
		data.value?.items?.find((i) => i.assignment === props.assignment),
)
const running = computed(() => tests.value + Number(!!work.value))
const describe = (item) => {
	if (item.position) return stages[item.stage] + ' · место ' + item.position
	if (item.progress)
		return (
			'Распознаём лист ' + item.progress.page + ' из ' + item.progress.total
		)
	const time =
		Math.floor(item.seconds / 60) + ' мин ' + (item.seconds % 60) + ' с'
	return stages[item.stage] + ' · осталось до ' + time
}
const progress = computed(() => {
	if (props.assignment) {
		if (!tests.value && work.value) return describe(work.value)
		const batch = data.value?.items.find(
			(i) =>
				i.progress && data.value.choices.some((a) => a.name === i.submission),
		)
		return batch ? describe(batch) : 'Проверка тестов · осталось ' + tests.value
	}
	const item = data.value?.items.find((i) => i.submission === props.submission)
	return item ? describe(item) : 'Тест проверяется'
})
const context = () =>
	props.assignment
		? { assignment: props.assignment }
		: { submission: props.submission }
let timer
let revision = 0
let disposed = false
async function load() {
	clearTimeout(timer)
	const request = ++revision
	try {
		const next = await call('lms.lms.quiz_ai.runs.panel', {
			...context(),
			show_queue: Number(expanded.value),
		})
		if (disposed || request !== revision || !next) return
		error.value = ''
		const previous = running.value
		data.value = next
		if (!next.enabled) return
		if (props.submission) emit('report', next.report || {})
		if (running.value < previous) emit('updated')
		if (expanded.value || running.value) timer = setTimeout(load, 4000)
	} catch {
		if (!disposed && request === revision)
			error.value = 'Не удалось получить очередь проверок.'
	}
}
function toggle() {
	expanded.value = !expanded.value
	load()
}
async function start() {
	sending.value = true
	try {
		await call('lms.lms.quiz_ai.runs.start', context())
		if (disposed) return
		emit('updated')
		await load()
	} catch {
		error.value = 'Не удалось запустить проверку.'
	} finally {
		sending.value = false
	}
}
defineExpose({ load })
onMounted(load)
onUnmounted(() => {
	disposed = true
	clearTimeout(timer)
})
</script>

<style scoped>
.grade-action {
	background: var(--surface-teal-8);
	color: var(--ink-base);
}
.grade-action:hover {
	background: var(--surface-teal-9);
}
</style>
