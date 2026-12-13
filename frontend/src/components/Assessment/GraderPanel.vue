<template>
	<section v-if="data?.enabled || error" class="my-4 space-y-3 rounded-6 border border-outline-gray-2 p-4 text-sm">
		<div v-if="data?.enabled" class="flex flex-wrap items-center gap-3">
			<button v-if="data.choices.length" class="rounded-5 bg-ink-gray-9 px-3 py-2 font-medium text-surface-white disabled:opacity-50"
				:disabled="sending || !selected.length" @click="start">
				{{ sending ? 'Добавляем в очередь…' : assignment ? 'Проверить домашку целиком' : 'Проверить тест автоматически' }}
			</button>
			<button class="inline-flex items-center gap-2 underline" :aria-expanded="expanded" @click="toggle">
				Очередь проверок · занято {{ data.occupied }} из 10
			</button>
		</div>
		<template v-if="assignment && data?.choices.length">
			<p class="text-ink-gray-6">К каждому тесту добавим общие файлы решения домашки. Уже выставленные оценки сохранятся.</p>
			<label v-for="group in groups" :key="group[0].quiz" class="flex flex-wrap items-center gap-2">
				<span>{{ group[0].title }}</span>
				<select v-model="selection[group[0].quiz]" class="rounded-4 border-outline-gray-2 text-sm">
					<option value="">Пропустить тест</option>
					<option v-for="a in group" :key="a.name" :value="a.name" :disabled="a.busy">
						{{ a.date }} · {{ a.name }} {{ a.busy ? '· проверяется' : '' }}
					</option>
				</select>
			</label>
		</template>
		<p v-if="error" role="alert" class="text-ink-orange-6">{{ error }} <button class="underline" @click="load">Обновить</button></p>
		<p v-if="data?.last_state === 'timeout'" role="status">Время истекло. Проверьте оставшиеся задания вручную.</p>
		<p v-if="data?.last_state === 'failed'" role="status">ИИ не смог завершить проверку. Проверьте файлы и повторите запуск.</p>
		<p v-if="message" role="status">{{ message }}</p>
		<div v-if="expanded && data" class="space-y-2">
			<p v-if="!data.items.length">В очереди нет доступных вам работ.</p>
			<router-link v-for="item in data.items" :key="item.submission"
				class="flex flex-wrap justify-between gap-2 rounded-4 bg-surface-gray-1 p-3"
				:to="{ name: 'QuizSubmission', params: { submission: item.submission } }">
				<span>{{ item.student }} · {{ item.title }} · {{ item.submission }}</span>
				<span>{{ stages[item.stage] }} · {{ item.position ? 'место ' + item.position : 'осталось до ' + item.seconds + ' с' }}</span>
			</router-link>
		</div>
		<details v-if="submission && data && Object.keys(data.report).length">
			<summary class="cursor-pointer">Пояснения ИИ для учителя</summary>
			<div v-for="(row, key) in data.report" :key="key" class="mt-2 break-words">
				<b>№ {{ row.number }}</b> {{ row.reason }}
				<p v-for="(page, i) in row.evidence" :key="i" class="text-ink-gray-6">{{ page.file }} · стр. {{ page.page }}</p>
				<p v-if="row.reference">Вариант ответа ИИ · {{ row.reference }}</p>
			</div>
		</details>
	</section>
</template>

<script setup>
import { call } from 'frappe-ui'
import { computed, onMounted, onUnmounted, ref } from 'vue'

const props = defineProps({ assignment: String, submission: String })
const emit = defineEmits(['updated'])
const stages = { queued: 'В очереди', ready: 'В очереди на оценку', extracting: 'Разбор условий',
	reading: 'Распознавание решений', matching: 'Сопоставление', checking: 'Тест проверяется' }
const data = ref()
const expanded = ref(false)
const sending = ref(false)
const selection = ref({})
const message = ref('')
const error = ref('')
const groups = computed(() => Object.values((data.value?.choices || []).reduce((all, a) => {
	;(all[a.quiz] ||= []).push(a)
	return all
}, Object.create(null))))
const selected = computed(() => data.value?.choices.filter(a => !a.busy && selection.value[a.quiz] === a.name).map(a => a.name) || [])
const context = () => props.assignment ? { assignment: props.assignment } : { submission: props.submission }
let timer
let revision = 0
async function load() {
	clearTimeout(timer)
	const request = ++revision
	try {
		const next = await call('lms.lms.quiz_ai.runs.panel', { ...context(), show_queue: Number(expanded.value) })
		if (request !== revision || !next) return
		error.value = ''
		const wasBusy = data.value?.choices?.some(a => a.busy)
		data.value = next
		if (!next.enabled) return
		for (const group of groups.value) {
			const quiz = group[0].quiz
			if (!(quiz in selection.value)) selection.value[quiz] = group.length === 1 ? group[0].name : ''
		}
		if (wasBusy && !next.choices.some(a => a.busy)) {
			message.value = ''
			emit('updated')
		}
		if (expanded.value || next.choices.some(a => a.busy)) timer = setTimeout(load, 4000)
	} catch {
		if (request === revision) error.value = 'Не удалось получить очередь проверок.'
	}
}
function toggle() {
	expanded.value = !expanded.value
	load()
}
async function start() {
	sending.value = true
	try {
		const result = await call('lms.lms.quiz_ai.runs.start', { ...context(), attempts: selected.value })
		message.value = result.started ? 'Добавлено в очередь · ' + result.started : 'Нет новых работ для проверки.'
		emit('updated')
		await load()
	} catch {
		error.value = 'Не удалось запустить проверку. Обновите список попыток.'
	} finally {
		sending.value = false
	}
}
onMounted(load)
onUnmounted(() => { revision++; clearTimeout(timer) })
</script>
