<template>
	<button
		v-if="!inline && items?.length"
		type="button"
		class="min-h-8 shrink-0 text-sm font-medium text-ink-teal-7 hover:underline"
		@click="opened = true"
	>
		{{ label }}
	</button>
	<component
		v-if="inline || opened"
		:is="inline ? 'div' : Dialog"
		v-bind="inline ? {} : { open: true, title: 'Проверка ИИ', size: '2xl' }"
		@update:open="opened = $event"
	>
		<div class="min-w-0 space-y-4 break-words text-sm leading-5">
			<div
				v-for="row in items"
				:key="row.name"
				:data-review-row="row.name"
				class="space-y-2 border-b border-outline-gray-2 pb-3 last:border-0"
			>
				<div class="flex flex-wrap items-center gap-2">
					<b v-if="row.number">Задание {{ row.number }}</b>
					<span
						v-if="row.ai_decision"
						class="rounded-5 px-2 py-1 text-xs font-medium"
						:class="verdicts[row.ai_decision].color"
					>
						{{ verdicts[row.ai_decision].symbol }} ИИ ·
						{{ verdicts[row.ai_decision].label }}
					</span>
					<b v-if="row.marks != null && (!row.editable || !row.submission)"
						>{{ row.marks }} / {{ row.total }}</b
					>
					<span v-if="row.overridden">Оценка учителя</span>
				</div>
				<template v-if="!inline">
					<div v-for="file in row.files" :key="file.name">
						<SolutionPhoto
							v-if="isPhoto(file)"
							:file="file"
							class="mx-auto max-h-[45vh] max-w-full object-contain"
						/>
						<a
							:href="safeUrl(file.file_url)"
							:download="file.file_name"
							class="text-xs underline"
							>{{ file.file_name }}</a
						>
					</div>
				</template>
				<div
					v-if="row.reason"
					class="space-y-1 rounded-6 bg-surface-gray-1 p-3"
				>
					<b>Разбор ИИ</b>
					<p class="whitespace-pre-line">{{ row.reason }}</p>
				</div>
				<details
					v-if="
						row.question_html || row.question || row.reference || row.answer
					"
					class="space-y-2"
				>
					<summary class="cursor-pointer py-1 font-medium text-ink-gray-7">
						Условие и ответы
					</summary>
					<div
						v-if="row.question_html"
						class="text-ink-gray-7 [&_img]:max-w-full"
						v-safe-html:rich="row.question_html"
					></div>
					<p
						v-else-if="row.question"
						class="whitespace-pre-line text-ink-gray-7"
					>
						<b>Условие</b> · {{ row.question }}
					</p>
					<p v-if="row.answer"><b>Ответ ученика</b> · {{ row.answer }}</p>
					<p v-if="row.reference">
						<b>Вариант ответа ИИ</b> · {{ row.reference }}
					</p>
				</details>
				<div
					v-if="row.editable && row.submission"
					class="flex flex-wrap items-center gap-2"
				>
					<label
						>Балл
						<input
							v-model.number="marks[row.name]"
							:aria-label="'Балл за задание ' + row.number"
							:disabled="saving"
							@input="feedback = null"
							@keydown.esc="cancelEdit($event, row)"
							class="w-16 rounded-5 border border-outline-gray-3 p-1"
							type="number"
							@keydown.left.stop
							@keydown.right.stop
							min="0"
							:max="row.total"
							step="1"
						/>
						/ {{ row.total }}</label
					>
					<template v-if="marks[row.name] !== (row.marks ?? '')">
						<Button
							:loading="saving"
							:disabled="saving || !valid(row)"
							@click="save(row)"
							>Сохранить</Button
						>
						<Button variant="ghost" :disabled="saving" @click="reset(row)"
							>Отменить</Button
						>
						<p v-if="!valid(row)" role="status" class="w-full text-ink-red-6">
							Введите целое число от 0 до {{ row.total }}.
						</p>
					</template>
				</div>
				<p
					v-if="feedback?.name === row.name"
					role="status"
					:class="feedback.error ? 'text-ink-red-6' : 'text-ink-green-7'"
				>
					{{ feedback.message }}
				</p>
			</div>
		</div>
	</component>
</template>

<script setup>
import { Button, Dialog, call } from 'frappe-ui'
import { ref, watch } from 'vue'
import { isPhoto, verdicts } from '@/utils/solutionReview'
import SolutionPhoto from '@/components/SolutionPhoto.vue'
import { safeUrl } from '@/utils/safeUrl'

const props = defineProps({
	items: Array,
	inline: Boolean,
	label: { type: String, default: 'Подробнее' },
})
const emit = defineEmits(['saved'])
const opened = ref(false)
const saving = ref(false)
const feedback = ref(null)
function cancelEdit(event, row) {
	if (marks.value[row.name] === (row.marks ?? '')) return
	event.stopPropagation()
	event.preventDefault()
	reset(row)
}
function reset(row) {
	marks.value[row.name] = row.marks ?? ''
	feedback.value = null
}
const marks = ref({})
watch(
	[opened, () => props.items?.map((r) => r.name).join(',')],
	() => {
		marks.value = Object.fromEntries(
			(props.items || []).map((r) => [r.name, r.marks ?? '']),
		)
		feedback.value = null
	},
	{ immediate: true },
)
function valid(row) {
	const n = marks.value[row.name]
	return Number.isInteger(n) && n >= 0 && n <= row.total && n !== row.marks
}
async function save(row) {
	if (saving.value || !valid(row)) return
	saving.value = true
	try {
		await call(
			'lms.lms.doctype.lms_quiz_submission.lms_quiz_submission.save_submission_grades',
			{
				submission: row.submission,
				grades: [{ name: row.name, marks: marks.value[row.name] }],
			},
		)
		feedback.value = { name: row.name, message: 'Балл сохранён' }
		emit('saved')
	} catch {
		feedback.value = {
			name: row.name,
			error: true,
			message: 'Не удалось сохранить балл. Повторите попытку.',
		}
	} finally {
		saving.value = false
	}
}
</script>
