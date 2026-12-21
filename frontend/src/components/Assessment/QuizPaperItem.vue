<template>
	<section
		class="paper-item"
		:class="{ theory: cardOrder }"
		data-testid="quiz-sheet-item"
		:data-checked="checked || undefined"
	>
		<div v-if="!cardOrder" class="paper-head">
			<b>{{ __('Question {0} of {1}').format(number, total) }}</b>
			<slot name="source" />
			<span v-if="details.source_number">№ {{ details.source_number }} в PDF</span>
			<span
				>{{ question.marks ?? 1 }}
				{{ (question.marks ?? 1) === 1 ? __('Mark') : __('Marks') }}</span
			>
			<div class="tools" v-if="prompt.hasImage">
				<button
					v-if="prompt.text"
					type="button"
					:aria-pressed="reading"
					@click="reading = !reading"
				>
					<span class="lucide-book-open" />{{ reading ? 'Оригинал' : 'Текст' }}
				</button>
				<button type="button" @click="openImage">
					<span class="lucide-zoom-in" />Увеличить
				</button>
			</div>
		</div>
		<details v-if="common" class="common">
			<summary>Общее условие</summary>
			<div class="prompt" v-safe-html:rich="common"></div>
		</details>
		<div
			v-show="!reading"
			class="prompt"
			:class="{ scan: prompt.hasImage }"
			@click="imageClick"
			v-safe-html:rich="questionHtml"
		></div>
		<div v-if="reading" class="reading">
			<p>Текст с изображения. Сверьте формулы и таблицы с оригиналом.</p>
			{{ prompt.text }}
		</div>
		<dialog
			ref="viewer"
			class="paper-viewer"
			aria-label="Условие задания"
			@click.self="viewer?.close()"
		>
			<div class="tools">
				<button
					type="button"
					aria-label="Уменьшить"
					@click="scale = Math.max(100, scale - 50)"
				>
					<span class="lucide-minus" />
				</button>
				<button type="button" @click="scale = 100">По ширине</button>
				<button
					type="button"
					aria-label="Увеличить"
					@click="scale = Math.min(500, scale + 50)"
				>
					<span class="lucide-plus" />
				</button>
				<button type="button" aria-label="Закрыть" @click="viewer?.close()">
					<span class="lucide-x" />
				</button>
			</div>
			<div class="pane">
				<div
					v-if="zoomed"
					:style="{ width: scale + '%' }"
					class="prompt"
					v-safe-html:rich="questionHtml"
				></div>
			</div>
		</dialog>

		<div
			v-if="details.type === 'Open Ended'"
			data-testid="quiz-open-ended-upload-note"
			class="written"
		>
			<span class="lucide-paperclip" />
			<div>
				<b>{{ __('Answer with a written solution') }}</b>
				<p>
					{{
						__(
							'This task is answered with a written solution: solve it and attach the file with your work in the «Solution files» panel below — one set of files for the whole test.'
						)
					}}
				</p>
				<p>{{ __('Marked by your instructor') }}</p>
			</div>
		</div>
		<template v-else-if="choices">
			<div class="instructions" :class="{ 'sr-only': prompt.imported && compact }">
				{{
					details.multiple ? __('Choose all answers that apply') : __('Choose one answer')
				}}
			</div>
			<div class="options" :class="{ compact }">
				<label
					v-for="opt in options"
					:key="opt.index"
					:class="{ selected: answer.includes(opt.value) }"
				>
					<input
						:type="details.multiple ? 'checkbox' : 'radio'"
						:name="group"
						:checked="answer.includes(opt.value)"
						:disabled="checked || busy"
						@change="emit('pick', opt.index)"
					/>
					<span v-if="numbered && !cardOrder">{{ opt.index }}</span>
					<span v-else-if="compact"
						><span class="index">{{ opt.index }}) </span>{{ opt.caption }}</span
					>
					<span v-else class="option-text" v-safe-html:rich="opt.value"></span>
					<span
						v-if="
							(verdict.length === 1 ? verdict[0] : verdict[opt.index - 1]) === 1 &&
							answer.includes(opt.value)
						"
						class="lucide-check-circle option-mark"
					/>
				</label>
			</div>
		</template>

		<p v-if="details.manual_only" class="text-sm text-ink-gray-7">Ответ проверит преподаватель.</p>
		<p v-if="explanation" class="my-3 text-sm text-ink-gray-8">{{ explanation }}</p>
		<div class="answer-row">
			<div v-if="!cardOrder && details.type !== 'Open Ended'" class="entry">
				<span class="entry-label">{{ __('Answer') }}</span>
				<div v-if="tiles" class="tiles" :style="{ '--size': tiles.length }">
					<span
						v-for="(ch, i) in tiles"
						:key="i"
						class="slot"
						:class="{ cursor: focusIndex === i }"
					>
						<span v-if="tiles.trim()" class="letter">{{ ch }}</span>
						<b>{{ display[i] }}</b>
					</span>
					<input
						ref="native"
						class="native"
						type="text"
						inputmode="numeric"
						autocomplete="off"
						:value="display"
						:aria-label="inputLabel"
						:disabled="checked || busy"
						@input="edit"
						@focus="cursor"
						@keyup="cursor"
						@click="position"
						@blur="focusIndex = -1"
						@keydown.enter.prevent="native?.blur()"
						@paste="paste"
					/>
				</div>
				<textarea
					v-else-if="!choices"
					rows="1"
					:aria-label="inputLabel"
					class="typed"
					:value="display"
					:disabled="checked || busy"
					@input="emit('type', [($event.target as HTMLTextAreaElement).value])"
				/>
				<span v-else class="choice-numbers">{{ display || '—' }}</span>
				<button
					v-if="tiles"
					type="button"
					aria-label="Стереть последнюю цифру"
					class="erase"
					:disabled="!display || checked || busy"
					@click="apply(display.slice(0, -1))"
				>
					<span class="lucide-delete" />
				</button>
			</div>
			<div class="paper-actions" aria-live="polite">
				<span v-if="checked && details.manual_only" class="source">Ответ зафиксирован</span>
				<template v-else-if="checked">
					<span
						data-testid="quiz-feedback"
						class="verdict"
						:class="correct ? 'right' : 'wrong'"
					>
						<span :class="correct ? 'lucide-check' : 'lucide-x'" />{{
							correct ? __('Correct') : __('Incorrect')
						}}
					</span>
					<span class="source"><span class="lucide-lock-keyhole" />Автопроверка</span>
				</template>
				<template v-else>
					<button
						v-if="canCheck && !details.manual_only && details.type !== 'Open Ended'"
						type="button"
						:disabled="!ready || busy"
						:aria-busy="busy"
						title="После проверки изменить этот ответ нельзя"
						class="lms-quiz-secondary check-now"
						@click="emit('check')"
					>
						<span
							:class="busy ? 'lucide-loader-circle animate-spin' : 'lucide-circle-check'"
						/>{{ __('Check') }}
					</button>
					<button
						type="button"
						class="flag"
						:aria-pressed="flagged"
						@click="emit('flag', !flagged)"
					>
						<span class="lucide-flag" />{{ flagged ? 'Отмечено' : 'Вернуться' }}
					</button>
				</template>
			</div>
		</div>
	</section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { AnswerVerdict, QuizQuestionDetails, QuizQuestionRow } from '@/types'
import { paperOptions, paperPrompt, sharedInstruction } from '@/utils/quizPaper'

const props = defineProps<{
	cardOrder?: number[]
	previousPrompt?: string
	details: QuizQuestionDetails
	question: QuizQuestionRow
	answer: (string | null | undefined)[]
	verdict: AnswerVerdict[]
	correct: boolean
	busy: boolean
	canCheck: boolean
	flagged: boolean
	number: number
	total: number
	group: string
}>()
const emit = defineEmits<{
	pick: [number]
	type: [string[]]
	check: []
	flag: [boolean]
}>()
const reading = ref(false)
const viewer = ref<HTMLDialogElement>()
const zoomed = ref(false)
const scale = ref(100)
function openImage() {
	zoomed.value = true
	scale.value = window.innerWidth < 650 ? 225 : 110
	viewer.value?.showModal()
}
function imageClick(event: MouseEvent) {
	if ((event.target as HTMLElement)?.tagName === 'IMG') openImage()
}
const checked = computed(() => !!props.verdict.length)
const prompt = computed(() => paperPrompt(props.details.question))
const common = computed(() =>
	props.previousPrompt
		? sharedInstruction([props.previousPrompt, props.details.question])
		: ''
)
const questionHtml = computed(() =>
	prompt.value.imported
		? props.details.question.replace(/^\s*<p>Task \d+<\/p>/i, '')
		: props.details.question.slice(common.value.length)
)
const options = computed(() => {
	const rows = paperOptions(props.details)
	const order = props.cardOrder
	return order ? rows.sort((a, b) => order.indexOf(a.index) - order.indexOf(b.index)) : rows
})
const explanation = computed(() => {
	if (props.details.manual_only || !props.cardOrder || !checked.value) return ''
	const selected = options.value.find((opt) => props.answer.includes(opt.value))
	return selected ? props.details[`explanation_${selected.index}`] : ''
})
const choices = computed(() => props.details.type === 'Choices')
const numbered = computed(
	() =>
		(options.value.length > 0 && options.value.every((o) => o.value === String(o.index))) ||
		(prompt.value.imported &&
			options.value.some((o) => !o.caption || /\n|Запишите|Ответ:/.test(o.caption)))
)
const compact = computed(
	() =>
		!props.cardOrder && (numbered.value ||
		options.value.every((o) => o.caption.length <= 8 && !/[<&]/.test(o.caption)))
)
const indexes = computed(() =>
	props.answer.map((v) => options.value.find((o) => o.value === v)?.index).filter(Boolean)
)
const canTypeChoice = computed(
	() => choices.value && options.value.every((o) => o.index < 10)
)
const display = computed(() =>
	choices.value
		? indexes.value.join(canTypeChoice.value ? '' : ', ')
		: props.answer[0] || ''
)
const tiles = computed(() => {
	if (choices.value) {
		if (!canTypeChoice.value) return ''
		const count = props.details.multiple
			? prompt.value.cells.length || Math.max(2, indexes.value.length)
			: 1
		return ' '.repeat(Math.max(count, indexes.value.length))
	}
	// A guessed length is never a constraint on text, decimal or formula answers.
	return /^\d*$/.test(display.value) && display.value.length <= prompt.value.cells.length
		? prompt.value.cells
		: ''
})
const ready = computed(
	() =>
		!!display.value.trim() &&
		(!tiles.value || display.value.length >= prompt.value.cells.length)
)
const inputLabel = computed(() =>
	`Ответ на задание ${props.number} ${tiles.value.trim()}`.trim()
)
const native = ref<HTMLInputElement>()
const focusIndex = ref(-1)
const cursor = () => {
	focusIndex.value = Math.min(native.value?.selectionStart || 0, tiles.value.length - 1)
}
function position(e: MouseEvent) {
	const target = native.value
	if (!target) return
	const rect = target.getBoundingClientRect()
	const index = Math.max(
		0,
		Math.min(
			display.value.length,
			Math.floor(((e.clientX - rect.left) * tiles.value.length) / rect.width)
		)
	)
	target.setSelectionRange(index, Math.min(index + 1, display.value.length))
	cursor()
}
function apply(value: string) {
	if (props.busy || checked.value) return
	if (!choices.value) {
		emit('type', value ? [value] : [])
		return
	}
	const result = Array.from(
		value,
		(digit) => options.value.find((o) => o.index === Number(digit))?.value
	)
	if (
		result.some((v) => !v) ||
		(!props.details.multiple && result.length > 1) ||
		new Set(result).size !== result.length
	)
		return
	emit('type', result as string[])
}
function edit(e: Event) {
	const target = e.target as HTMLInputElement
	const value = target.value.replace(/\s+/g, '')
	const index = target.selectionStart || 0
	if (!choices.value || /^\d*$/.test(value)) apply(value)
	if (choices.value && target.value !== display.value) target.value = display.value
	focusIndex.value = Math.min(index, tiles.value.length - 1)
}
function paste(e: ClipboardEvent) {
	const value = e.clipboardData?.getData('text')?.replace(/\s+/g, '')
	if (value && value.length === tiles.value.length) {
		e.preventDefault()
		apply(value)
	}
}
</script>

<style scoped>
.paper-item {
	container-type: inline-size;
	padding: 10px clamp(12px, 2.4vw, 24px) 16px;
	scroll-margin-top: 6rem;
	border-bottom: 1px solid var(--lms-border-decorative, var(--outline-gray-2));
	--teal: var(--lms-action, var(--ink-blue-6));
	--ink: var(--lms-text, var(--ink-gray-9));
	--muted: var(--lms-text-secondary, var(--ink-gray-6));
	--line: var(--lms-border-decorative, var(--outline-gray-3));
	color: var(--ink);
	font-size: 15px;
	overflow-wrap: anywhere;
}
.paper-head,
.tools,
.answer-row,
.entry,
.paper-actions,
.verdict,
.source,
.paper-item button,
.written {
	display: flex;
	align-items: center;
}
.paper-head {
	flex-wrap: wrap;
	gap: 4px 10px;
	color: var(--muted);
	font-size: 12px;
	min-height: 38px;
}
.paper-head b {
	font-size: 15px;
	font-weight: 600;
	color: var(--ink);
}
.tools,
.paper-actions {
	margin-left: auto;
	justify-content: flex-end;
	gap: 4px;
}
.paper-item button,
.paper-item .paper-actions button.lms-quiz-secondary.check-now {
	background: transparent;
	color: var(--muted);
	font-size: 13px;
	font-weight: 400;
	justify-content: center;
	gap: 5px;
	border: none;
	border-radius: 6px;
	min-height: 44px;
	padding: 0 6px;
	white-space: nowrap;
	cursor: pointer;
}
.paper-item button:hover:not(:disabled),
.paper-item .paper-actions button.check-now:hover:not(:disabled),
.flag[aria-pressed='true'] {
	color: var(--teal);
	background: color-mix(in srgb, var(--teal) 8%, transparent);
}
.paper-item button:disabled {
	opacity: 0.5;
	cursor: default;
}
.paper-item [class*='lucide-'] {
	display: inline-block;
	width: 16px;
	height: 16px;
	flex-shrink: 0;
}
.common summary {
	cursor: pointer;
	color: var(--teal);
	font-weight: 500;
	font-size: 14px;
	padding: 6px 0;
}
.prompt,
.reading {
	line-height: 1.55;
	margin: 6px 0 14px;
	max-width: 100%;
	overflow: auto;
}
.prompt :deep(img),
.option-text :deep(img) {
	max-width: 100%;
	height: auto;
}
.scan :deep(img) {
	cursor: zoom-in;
}
.prompt :deep(p) {
	margin-bottom: 0.55em;
}
.prompt :deep(p:last-child) {
	margin-bottom: 0;
}
.reading {
	white-space: pre-wrap;
}
.reading p,
.instructions,
.written p {
	font-size: 13px;
	line-height: 1.5;
	color: var(--muted);
	margin: 4px 0 8px;
}
.written {
	gap: 12px;
	align-items: baseline;
	padding: 12px;
	border-radius: 8px;
	background: var(--surface-gray-1);
}
.paper-viewer {
	padding: 10px;
	overflow: hidden;
	margin: auto;
	width: min(96vw, 1150px);
	max-width: 96vw;
	max-height: 95dvh;
	color: var(--ink);
	background: var(--lms-background, var(--surface-base));
	border-radius: 12px;
}
.paper-viewer::backdrop {
	background: color-mix(in srgb, var(--ink-gray-9) 64%, transparent);
}
.paper-viewer .tools {
	justify-content: center;
}
.paper-viewer .tools button {
	min-width: 44px;
}
.pane {
	overflow: auto;
	max-height: calc(95dvh - 70px);
	overscroll-behavior: contain;
}
.pane .prompt {
	max-width: none;
}
.pane :deep(img) {
	width: 100%;
	height: auto;
}
.options {
	display: grid;
	grid-template-columns: minmax(0, 1fr);
	gap: 7px;
}
.options.compact {
	grid-template-columns: repeat(auto-fit, minmax(44px, 1fr));
	max-width: 500px;
	gap: 6px;
}
.options label {
	position: relative;
	display: flex;
	align-items: center;
	min-height: 48px;
	gap: 8px;
	border: 1px solid var(--line);
	border-radius: 7px;
	padding: 8px 26px 8px 12px;
	line-height: 1.4;
	cursor: pointer;
}
.options label.selected {
	border-color: var(--teal);
	background: color-mix(in srgb, var(--teal) 9%, transparent);
	color: var(--teal);
}
.options label:has(input:disabled) {
	cursor: default;
}
.options label:has(input:focus-visible),
.tiles:focus-within {
	outline: 2px solid var(--teal);
	outline-offset: 2px;
}
.option-text {
	min-width: 0;
	overflow: auto;
}
.compact label {
	justify-content: center;
	padding: 6px 3px;
}
.compact input {
	position: absolute;
	width: 1px;
	height: 1px;
	opacity: 0;
}
.index {
	font-size: 13px;
	color: var(--muted);
}
.option-mark {
	position: absolute;
	right: 5px;
	color: var(--lms-verdict-correct, var(--ink-green-7));
}
.compact .option-mark {
	top: 0;
	right: 0;
	width: 12px;
	height: 12px;
}
.answer-row {
	margin-top: 12px;
	justify-content: space-between;
	gap: 6px 12px;
	flex-wrap: wrap;
}
.entry {
	flex: 1 1 270px;
	min-width: 0;
	gap: 9px;
}
.entry-label {
	font-size: 14px;
	font-weight: 500;
	flex-shrink: 0;
}
.tiles {
	position: relative;
	display: flex;
	min-width: 0;
	border: 1px solid var(--lms-field-border, var(--outline-gray-4));
	border-radius: 5px;
	flex: 0 1 calc(var(--size) * 45px);
}
.slot {
	height: 48px;
	display: grid;
	place-items: center;
	flex: 1;
	min-width: 0;
	color: var(--teal);
	font-size: 23px;
}
.slot + .slot {
	border-left: 1px solid var(--lms-field-border, var(--outline-gray-4));
}
.slot.cursor {
	background: color-mix(in srgb, var(--teal) 12%, transparent);
}
.slot .letter {
	font-size: 11px;
	color: var(--muted);
	line-height: 1;
	padding-top: 3px;
}
.slot b {
	font-weight: 500;
	line-height: 1;
	min-height: 23px;
}
.native {
	position: absolute;
	inset: 0;
	opacity: 0.001;
	width: 100%;
	height: 100%;
	cursor: text;
	font-size: 18px;
}
.typed {
	min-height: 48px;
	min-width: 0;
	flex: 1 1 360px;
	max-width: 540px;
	resize: vertical;
	font-size: 18px;
	padding: 10px;
	border: 1px solid var(--lms-field-border, var(--outline-gray-4));
	border-radius: 6px;
	color: var(--ink);
	background: transparent;
}
.erase {
	flex: 0 0 40px;
}
.erase:disabled {
	visibility: hidden;
}
.paper-actions {
	height: 46px;
	flex: 0 0 min(222px, 100%);
	white-space: nowrap;
	gap: 5px;
}
.verdict,
.source {
	gap: 4px;
	font-size: 13px;
}
.verdict {
	padding: 6px 8px;
	border-radius: 6px;
	font-weight: 500;
}
.source {
	color: var(--muted);
	font-size: 12px;
	margin: 0 5px;
}
.source [class*='lucide-'] {
	width: 13px;
	height: 13px;
}
.right,
.paper-item:has(.right) :is(.tiles, .typed) {
	background: var(--surface-green-1);
	color: var(--lms-verdict-correct, var(--ink-green-7));
	border-color: var(--outline-green-3);
}
.wrong,
.paper-item:has(.wrong) :is(.tiles, .typed) {
	background: var(--surface-red-1);
	color: var(--lms-verdict-wrong, var(--ink-red-7));
	border-color: var(--outline-red-3);
}
.paper-item[data-checked] .slot {
	color: inherit;
}
@container (max-width:560px) {
	.entry {
		flex-basis: 100%;
	}
	.paper-head {
		gap: 2px 6px;
	}
	.paper-head button {
		padding: 0 4px;
	}
}
@container (max-width:360px) {
	.paper-head > span {
		display: none;
	}
	.paper-head b {
		font-size: 14px;
	}
	.paper-head button {
		font-size: 12px;
		gap: 3px;
		padding: 0 2px;
	}
}
.theory.paper-item {
	max-width: 640px;
	margin: 0 auto;
	padding: clamp(14px, 4vw, 32px);
}
.theory .prompt {
	text-align: center;
	font-size: clamp(24px, 5vw, 36px);
	line-height: 1.4;
	padding-block: 20px;
	overflow-wrap: anywhere;
}
.theory .options label { border-radius: 12px; min-height: 52px; }
.theory .answer-row { justify-content: flex-end; }
</style>
