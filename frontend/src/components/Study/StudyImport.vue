<template>
	<StudyDialog
		class="import-dialog"
		:title="preview ? 'Проверьте результаты' : 'Импорт статистики с ИИ'"
		@close="close"
	>
		<div v-if="!preview" class="stack">
			<p>
				Выберите ведомость или работу с баллами. В файле могут быть результаты
				нескольких учеников.
			</p>
			<label class="source" :class="{ busy: reading }">
				<input
					class="sr-only"
					type="file"
					:accept="extensions"
					:disabled="reading"
					@change="choose"
				/>
				<span class="lucide-file-up size-6 accent" aria-hidden="true" />
				<b>{{ file?.name || 'Выбрать файл' }}</b>
				<small v-if="file"
					>{{ Math.ceil(file.size / 1024).toLocaleString('ru-RU') }} КБ ·
					Выбрать другой</small
				>
				<small v-else
					>XLSX, DOCX, PDF, CSV, TXT, JPG, PNG или WebP · до 10 МБ</small
				>
			</label>
			<small
				>До 50 работ, 20 страниц PDF или 60 000 символов. В одной работе до 100
				заданий.</small
			>
			<p v-if="reading" role="status" class="muted">
				GLM разбирает документ. Это может занять несколько минут. Оставьте окно
				открытым.
			</p>
			<small v-else
				>При запуске разбора содержимое файла будет отправлено в GLM‑5.4 Max.
				Удалите из файла лишние личные данные. Результаты попадут в статистику
				только после подтверждения.</small
			>
		</div>
		<template v-else>
			<div class="between">
				<b>{{ file.name }}</b
				><button class="link" :disabled="saving" @click="reset">
					Другой файл
				</button>
			</div>
			<small
				>Найдено работ · {{ works.length }}. Проверьте учеников и баллы.
				Исключите работы, которые не нужно импортировать.</small
			>
			<p v-if="preview.warning" class="warn muted mt-2">
				{{ preview.warning }}
			</p>
			<fieldset class="stack mt-3" :disabled="saving">
				<label v-if="preview.groups.length"
					>Группа для выбранных работ
					<select class="field" v-model="group">
						<option value="">Без группы</option>
						<option v-for="g in preview.groups" :key="g.name" :value="g.name">
							{{ g.title }}
						</option>
					</select>
				</label>
				<article
					v-for="(w, index) in works"
					:key="index"
					:id="'import-work-' + index"
					class="panel stack"
				>
					<div class="between">
						<b>Работа {{ index + 1 }}</b>
						<b v-if="w.include" class="accent"
							>{{ totals[index].score ?? '—' }} /
							{{ totals[index].maximum ?? '—' }}</b
						>
						<button
							type="button"
							class="link"
							:aria-label="
								(w.include ? 'Исключить работу ' : 'Вернуть работу ') +
								(index + 1)
							"
							@click="w.include = !w.include"
						>
							{{ w.include ? 'Исключить' : 'Вернуть' }}
						</button>
					</div>
					<small v-if="!w.include"
						>Пропускаем · {{ w.student || w.member }} · {{ w.title }}</small
					>
					<small v-else-if="w.student">В документе · {{ w.student }}</small>
					<template v-if="w.include">
						<label
							>Ученик
							<select v-model="w.member" class="field" required>
								<option value="">Выберите ученика</option>
								<option
									v-for="s in preview.students"
									:key="s.name"
									:value="s.name"
								>
									{{ s.full_name }} · {{ s.name }}
								</option>
							</select>
						</label>
						<div class="identity-fields">
							<label
								>Название работы<input
									class="field"
									v-model="w.title"
									maxlength="140"
									required
							/></label>
							<label
								>Дата<input
									class="field"
									v-model="w.date"
									type="date"
									:max="preview.today"
									required
							/></label>
						</div>
						<p class="warn" v-if="w.warning">{{ w.warning }}</p>
						<template v-if="w.cells.length">
							<div class="marks">
								<div class="grid-row meta">
									<span>№</span><span>Баллы</span><span>Макс.</span>
								</div>
								<div v-for="(cell, i) in w.cells" :key="i" class="grid-row">
									<input
										v-model.number="cell.n"
										class="field"
										type="number"
										step="1"
										min="1"
										max="500"
										required
										aria-label="Номер задания"
									/>
									<input
										v-model.number="cell.marks"
										class="field"
										type="number"
										step="0.01"
										min="0"
										:max="cell.maximum"
										required
										aria-label="Баллы"
									/>
									<input
										v-model.number="cell.maximum"
										class="field"
										type="number"
										step="0.01"
										min="0.01"
										max="100000"
										required
										aria-label="Максимум"
									/>
									<button
										class="tool"
										:aria-label="'Удалить задание ' + cell.n"
										@click="w.cells.splice(i, 1)"
									>
										<span class="lucide-trash-2 size-4" />
									</button>
								</div>
							</div>
							<p v-if="totals[index].differs" class="warn">
								В документе итог {{ w.score ?? '—' }} / {{ w.maximum ?? '—' }}.
								Будет сохранена сумма по заданиям.
							</p>
						</template>
						<template v-else>
							<div class="total-fields">
								<label
									>Всего баллов<input
										v-model.number="w.score"
										class="field"
										type="number"
										min="0"
										:max="w.maximum"
										step="0.01"
										required
								/></label>
								<label
									>Максимум<input
										v-model.number="w.maximum"
										class="field"
										type="number"
										min="0.01"
										max="100000"
										step="0.01"
										required
								/></label>
							</div>
							<small
								>Только итог. Без разбивки по заданиям работа не влияет на
								рейтинг.</small
							>
						</template>
						<div class="between">
							<button
								class="link"
								:disabled="w.cells.length >= 100"
								@click="addCell(w)"
							>
								+ Задание
							</button>
							<button
								v-if="w.cells.length"
								class="link"
								@click="keepTotal(w, totals[index])"
							>
								Оставить только итог
							</button>
							<button v-else-if="w.previous" class="link" @click="restore(w)">
								Вернуть задания
							</button>
						</div>
						<p v-if="totals[index].issue" class="warn" role="status">
							{{ totals[index].issue }}
						</p>
					</template>
				</article>
			</fieldset>
		</template>
		<footer>
			<p v-if="error" class="error" role="alert">{{ error }}</p>
			<button v-if="invalid !== -1" class="warn fix" @click="focusIssue">
				Проверьте работу {{ invalid + 1 }} ↑
			</button>
			<div class="between">
				<Button :disabled="saving" @click="close">Отмена</Button>
				<Button
					v-if="!preview"
					variant="solid"
					:disabled="reading || !file"
					:loading="reading"
					@click="start"
					>Разобрать с ИИ</Button
				>
				<Button
					v-else
					variant="solid"
					:disabled="!canSave"
					:loading="saving"
					@click="save"
					>Импортировать · {{ selected.length }}</Button
				>
			</div>
		</footer>
	</StudyDialog>
</template>

<script setup>
import { computed, inject, onMounted, onUnmounted, ref } from 'vue'
import { Button, call, FileUploadHandler } from 'frappe-ui'
import { resourceErrorMessage } from '@/utils/resource'
import StudyDialog from './StudyDialog.vue'

const props = defineProps({ member: String, initialGroup: String })
const emit = defineEmits(['close', 'imported'])
const api = 'lms.lms.study_import.'
const extensions = '.xlsx,.docx,.csv,.txt,.pdf,.png,.jpeg,.jpg,.webp'
const file = ref(null),
	preview = ref(null),
	works = ref([]),
	group = ref('')
const reading = ref(false),
	saving = ref(false),
	error = ref('')
let timer,
	token,
	disposed = false

function choose(event) {
	const input = event.target
	const source = input.files[0]
	if (!source) return
	input.value = ''
	file.value = null
	error.value = ''
	if (
		!extensions
			.split(',')
			.includes(source.name.slice(source.name.lastIndexOf('.')).toLowerCase())
	) {
		error.value = 'Этот формат не поддерживается. Выберите другой файл.'
	} else if (!source.size || source.size > 10 * 1024 * 1024) {
		error.value = 'Выберите непустой файл до 10 МБ.'
	} else file.value = source
}

function reset() {
	preview.value = null
	works.value = []
	file.value = null
	error.value = ''
}

function close() {
	if (!saving.value) emit('close')
}
const holdLayout = inject('holdPageLayout', null)
onMounted(() => {
	if (holdLayout) holdLayout.value = true
})
onUnmounted(() => {
	if (holdLayout) holdLayout.value = false
	disposed = true
	clearTimeout(timer)
})

async function start() {
	if (reading.value || !file.value) return
	error.value = ''
	reading.value = true
	try {
		const response = await new FileUploadHandler().upload(file.value, {
			upload_endpoint: '/api/method/' + api + 'upload',
			private: true,
		})
		token = response.token
		if (!disposed) await poll()
	} catch (e) {
		error.value = resourceErrorMessage(
			e,
			'Не удалось загрузить файл. Повторите попытку.'
		)
		reading.value = false
	}
}

function resolveStudent(label, students) {
	if (!label) return students.find((s) => s.name === props.member)?.name || ''
	const match = students.filter((s) =>
		[s.name, s.full_name].some((v) => v?.toLowerCase() === label.toLowerCase())
	)
	return match.length === 1 ? match[0].name : ''
}

async function poll() {
	try {
		const result = await call(api + 'preview', { token })
		if (disposed) return
		if (result.status === 'pending') {
			timer = setTimeout(poll, 2000)
			return
		}
		if (result.status === 'error') error.value = result.error
		else {
			works.value = result.works.map((w) => ({
				...w,
				include: true,
				member: resolveStudent(w.student, result.students),
			}))
			group.value = result.groups.some((g) => g.name === props.initialGroup)
				? props.initialGroup
				: ''
			preview.value = result
		}
	} catch (e) {
		error.value = resourceErrorMessage(
			e,
			'Не удалось получить результаты разбора.'
		)
	}
	reading.value = false
}

function keepTotal(work, total) {
	work.previous = {
		cells: work.cells,
		score: work.score,
		maximum: work.maximum,
	}
	work.score ??= total.score
	work.maximum ??= total.maximum
	work.cells = []
}
function restore(work) {
	Object.assign(work, work.previous)
	work.previous = null
}

function addCell(work) {
	const last = work.cells.at(-1)?.n
	work.cells.push({ n: last ? last + 1 : 1, marks: null, maximum: null })
}

const valid = (n) =>
	Number.isFinite(n) && n >= 0 && n <= 100000 && Number(n.toFixed(2)) === n
function summary(w) {
	const sum = (key) =>
		w.cells.every((c) => valid(c[key]))
			? Number(w.cells.reduce((s, c) => s + c[key], 0).toFixed(2))
			: null
	const score = w.cells.length ? sum('marks') : w.score
	const maximum = w.cells.length ? sum('maximum') : w.maximum
	const differs =
		(w.score != null && w.score !== score) ||
		(w.maximum != null && w.maximum !== maximum)
	let issue = ''
	if (!w.member) issue = 'Укажите ученика для этой работы.'
	else if (!w.title.trim() || /[<>]/.test(w.title))
		issue = 'Уточните название работы.'
	else if (
		!w.date ||
		w.date > preview.value.today ||
		w.date < '1000-01-01' ||
		!/^\d{4}-\d\d-\d\d$/.test(w.date) ||
		!Number.isFinite(Date.parse(w.date)) ||
		new Date(w.date).toISOString().slice(0, 10) !== w.date
	)
		issue = 'Уточните дату работы.'
	else if (
		w.cells.some((c) => !Number.isInteger(c.n) || c.n < 1 || c.n > 500) ||
		new Set(w.cells.map((c) => c.n)).size !== w.cells.length
	)
		issue = 'Нужны разные номера заданий от 1 до 500.'
	else if (
		(w.cells.length ? w.cells : [{ marks: score, maximum }]).some(
			(c) =>
				!valid(c.marks) ||
				!valid(c.maximum) ||
				!c.maximum ||
				c.marks > c.maximum
		)
	)
		issue =
			'Проверьте баллы и максимум. Допустимо до двух знаков после запятой.'
	return { score, maximum, differs, issue }
}
const totals = computed(() => works.value.map(summary))
const selected = computed(() => works.value.filter((w) => w.include))
const invalid = computed(() =>
	works.value.findIndex((w, i) => w.include && totals.value[i].issue)
)
function focusIssue() {
	document
		.getElementById('import-work-' + invalid.value)
		?.scrollIntoView({ block: 'start' })
}
const canSave = computed(
	() => !saving.value && selected.value.length > 0 && invalid.value === -1
)

async function save() {
	if (!canSave.value) return
	saving.value = true
	error.value = ''
	try {
		const result = await call(api + 'confirm', {
			token,
			group: group.value,
			works: selected.value.map(
				({ member, date, title, cells, score, maximum }) => ({
					member,
					date,
					title,
					cells,
					...(cells.length ? {} : { score, maximum }),
				})
			),
		})
		emit('imported', result.imported)
	} catch (e) {
		error.value = resourceErrorMessage(
			e,
			'Не удалось импортировать работы. Проверьте данные.'
		)
	} finally {
		saving.value = false
	}
}
</script>

<style scoped>
.study.dialog.import-dialog {
	width: min(640px, calc(100vw - 24px));
	padding-bottom: 0;
}
.source {
	display: grid;
	justify-items: center;
	gap: 8px;
	text-align: center;
	padding: 24px 12px;
	border: 1px dashed var(--outline-gray-3);
	border-radius: 12px;
	cursor: pointer;
}
.source:hover,
.source:focus-within {
	border-color: var(--ink-teal-7);
	background: var(--surface-teal-1);
}
.source.busy {
	cursor: progress;
}
article {
	scroll-margin-top: 68px;
}
.fix {
	display: block;
	padding-bottom: 10px;
}
fieldset,
label,
.grid-row > input {
	min-width: 0;
}
.identity-fields,
.total-fields,
.marks,
.grid-row {
	display: grid;
	gap: 8px;
	align-items: center;
}
.identity-fields {
	grid-template-columns: minmax(0, 1fr) 165px;
}
.total-fields {
	grid-template-columns: repeat(2, minmax(0, 1fr));
}
.grid-row {
	grid-template-columns: minmax(0, 0.8fr) minmax(0, 1fr) minmax(0, 1fr) auto;
}
.grid-row .field {
	width: 100%;
	padding-inline: 7px;
}
.grid-row .field:invalid {
	border-color: var(--ink-amber-7);
}
.grid-row.meta::after {
	content: '';
	width: 38px;
}
footer {
	position: sticky;
	bottom: 0;
	padding: 14px 0;
	background: var(--surface-base);
	border-top: 1px solid var(--outline-gray-2);
	margin-top: 14px;
}
@media (max-width: 520px) {
	.identity-fields {
		grid-template-columns: minmax(0, 1fr);
	}
	.marks,
	.grid-row {
		gap: 4px;
	}
	.grid-row.meta::after {
		width: 42px;
	}
	.grid-row .field {
		padding-inline: 4px;
	}
}
</style>
