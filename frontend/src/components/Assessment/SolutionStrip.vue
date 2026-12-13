<template>
	<div class="flex flex-wrap items-start gap-3">
		<button
			v-for="tile in tiles"
			:key="tile.key"
			type="button"
			class="group relative text-start text-xs focus-visible:outline-offset-2"
			:class="
				tile.file ? 'w-24 md:w-28' : 'rounded-5 px-1.5 hover:bg-surface-gray-1'
			"
			:aria-label="
				[tile.title, tile.file?.file_name, labels[tile.status], 'Подробнее']
					.filter(Boolean)
					.join(' · ')
			"
			@click="open(tile)"
		>
			<span
				v-if="tile.file"
				class="relative flex h-28 md:h-32 items-center justify-center overflow-hidden rounded-6 border border-outline-gray-2 bg-surface-gray-1 group-hover:border-outline-teal-5"
			>
				<img
					v-if="photo(tile.file)"
					:src="safeUrl(tile.file.file_url)"
					alt=""
					loading="lazy"
					class="size-full object-cover object-top"
				/>
				<span
					v-else
					class="flex w-full flex-col items-center gap-2 px-2 text-ink-gray-6"
				>
					<span class="lucide-file-text size-6" /><span
						class="w-full truncate"
						>{{ tile.file.file_name }}</span
					>
				</span>
				<span
					class="absolute inset-x-0 bottom-0 bg-surface-gray-7 py-1 text-center text-xs text-ink-base opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100"
					>Подробнее</span
				>
			</span>
			<span class="flex items-center gap-1.5 py-1.5 text-ink-gray-7">
				<span
					class="grid size-5 shrink-0 place-items-center rounded-full font-semibold"
					:class="[
						colors[tile.status],
						tile.file && 'absolute end-1.5 top-1.5 ring-2 ring-outline-gray-1',
					]"
				>
					<span
						v-if="tile.status === 'accepted'"
						class="lucide-check size-3.5"
					/>
					<span
						v-else-if="tile.status === 'rejected'"
						class="lucide-x size-3.5"
					/>
					<span
						v-else-if="tile.status === 'pending'"
						class="lucide-loader-circle size-3.5 animate-spin"
					/>
					<span v-else>{{ tile.status === 'waiting' ? '–' : '?' }}</span>
				</span>
				<span class="truncate">{{ tile.title }}</span>
				<span
					v-if="tile.file"
					class="lucide-expand ms-auto size-3.5 text-ink-gray-5"
				/>
			</span>
		</button>
	</div>
	<Dialog
		v-if="active"
		:open="true"
		size="4xl"
		:title="heading"
		@update:open="close"
	>
		<template #default>
			<div
				:key="selected"
				class="grid max-h-[69vh] min-w-0 gap-4 overflow-y-auto text-sm leading-5 md:max-h-none"
				:class="active.file && 'md:grid-cols-2'"
			>
				<div v-if="active.file" class="min-w-0">
					<div
						v-if="photo(active.file)"
						class="max-h-[55vh] overflow-auto rounded-6 bg-surface-gray-1 md:max-h-[65vh]"
					>
						<button
							type="button"
							class="block"
							:class="
								zoom ? 'w-[190%] cursor-zoom-out' : 'w-full cursor-zoom-in'
							"
							:aria-label="zoom ? 'Уменьшить' : 'Увеличить'"
							@click="zoom = !zoom"
						>
							<img
								:src="safeUrl(active.file.file_url)"
								class="w-full"
								:alt="active.file.file_name"
							/>
						</button>
					</div>
					<a
						class="mt-2 inline-flex max-w-full items-center gap-2 text-ink-teal-7"
						:href="safeUrl(active.file.file_url)"
						:download="active.file.file_name"
					>
						<span class="lucide-download size-4 shrink-0" /><span
							class="truncate"
							>{{ active.file.file_name }}</span
						>
					</a>
				</div>
				<div
					class="min-w-0 space-y-4 break-words md:max-h-[65vh] md:overflow-y-auto"
				>
					<div
						v-for="row in active.rows"
						:key="row.name"
						class="space-y-2 border-b border-outline-gray-2 pb-3 last:border-0"
					>
						<div class="flex flex-wrap items-center gap-2">
							<b v-if="row.number">Задание {{ row.number }}</b>
							<span
								class="rounded-5 px-2 py-1 text-xs font-medium"
								:class="colors[row.status]"
								>{{ labels[row.status] }}</span
							>
							<b v-if="row.marks != null">{{ row.marks }} / {{ row.total }}</b>
							<span v-if="row.overridden">Оценка учителя</span>
						</div>
						<div
							v-if="row.reason"
							class="space-y-1 rounded-6 bg-surface-gray-1 p-3"
						>
							<b>Разбор ИИ</b>
							<p class="whitespace-pre-line">{{ row.reason }}</p>
						</div>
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
						<div
							v-if="row.editable && submission"
							class="flex flex-wrap items-center gap-2"
						>
							<label
								>Балл
								<input
									v-model.number="marks[row.name]"
									class="w-16 rounded-5 border border-outline-gray-3 p-1"
									type="number"
									min="0"
									:max="row.total"
									step="1"
								/>
								/ {{ row.total }}</label
							>
							<Button :disabled="saving || !valid(row)" @click="save(row)"
								>Сохранить</Button
							>
						</div>
					</div>
					<p v-if="error" role="alert" class="text-ink-red-5">{{ error }}</p>
				</div>
			</div>
		</template>
		<template #actions>
			<div class="flex w-full items-center gap-2">
				<template v-if="tiles.length > 1">
					<Button
						aria-label="Предыдущий лист"
						:disabled="saving"
						@click="step(-1)"
						>←</Button
					>
					<span class="text-sm text-ink-gray-6"
						>{{ index + 1 }} / {{ tiles.length }}</span
					>
					<Button
						aria-label="Следующий лист"
						:disabled="saving"
						@click="step(1)"
						>→</Button
					>
				</template>
				<Button class="ms-auto" :disabled="saving" @click="close"
					>Закрыть</Button
				>
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { Button, Dialog, call } from 'frappe-ui'
import { computed, ref } from 'vue'
import { safeUrl } from '@/utils/safeUrl'

const props = defineProps({ items: Array, files: Array, submission: String })
const emit = defineEmits(['saved'])
const labels = {
	accepted: 'Верно',
	rejected: 'Неверно',
	manual: 'Нужна проверка',
	waiting: 'Без оценки',
	partial: 'Частично верно',
	pending: 'Проверяется',
}
const colors = {
	accepted: 'bg-surface-green-7 text-ink-base',
	rejected: 'bg-surface-red-7 text-ink-base',
	manual: 'bg-surface-orange-1 text-ink-orange-6',
	partial: 'bg-surface-orange-1 text-ink-orange-6',
	waiting: 'bg-surface-gray-2 text-ink-gray-7',
	pending: 'bg-surface-blue-2 text-ink-blue-6',
}
const photo = (f) => /\.(jpe?g|webp|png|gif|bmp)$/i.test(f.file_name)
const tiles = computed(() => {
	const map = new Map()
	function add(row, file) {
		const key = file ? 'file-' + file.name : 'row-' + row.name
		if (!map.has(key)) map.set(key, { key, file, rows: [] })
		map.get(key).rows.push(row)
	}
	for (const r of props.items || []) {
		if (r.files?.length) r.files.forEach((f) => add(r, f))
		else add(r)
	}
	for (const [i, file] of (props.files || []).entries())
		add({ name: file.name, status: 'waiting', sheet: i + 1 }, file)
	return [...map.values()]
		.sort((a, b) => Number(!!b.file) - Number(!!a.file))
		.map((tile, i) => {
			const numbers = tile.rows.map((r) => r.number).filter(Boolean)
			const title = numbers.length
				? '№ ' + numbers.join(', ')
				: 'Лист ' + (tile.rows[0].sheet || i + 1)
			const first = tile.rows[0].status
			const status = tile.rows.some((r) => r.status === 'rejected')
				? 'rejected'
				: tile.rows.every((r) => r.status === first)
					? first
					: 'manual'
			return { ...tile, title, status }
		})
})
const selected = ref()
const saving = ref(false)
const error = ref('')
const zoom = ref(false)
const marks = ref({})
const index = computed(() =>
	tiles.value.findIndex((t) => t.key === selected.value),
)
const active = computed(() => tiles.value[index.value])
const heading = computed(() => {
	if (!active.value?.rows[0].number) return active.value?.title
	return (
		(active.value.rows.length > 1 ? 'Задания ' : 'Задание ') +
		active.value.title
	)
})
function open(tile) {
	selected.value = tile.key
	marks.value = Object.fromEntries(
		tile.rows.map((r) => [r.name, r.marks ?? '']),
	)
	error.value = ''
	zoom.value = false
}
function close() {
	if (!saving.value) selected.value = undefined
}
function step(delta) {
	open(
		tiles.value[
			(index.value + delta + tiles.value.length) % tiles.value.length
		],
	)
}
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
				submission: props.submission,
				grades: [{ name: row.name, marks: marks.value[row.name] }],
			},
		)
		selected.value = undefined
		emit('saved')
	} catch {
		error.value = 'Не удалось сохранить балл. Обновите проверку.'
	} finally {
		saving.value = false
	}
}
</script>
