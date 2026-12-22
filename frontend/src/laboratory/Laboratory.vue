<template>
	<div class="lab study h-full overflow-y-auto">
		<PageHeader
			:breadcrumbs="[
				{ label: 'Тесты', route: { name: 'Quizzes' } },
				{ label: 'Лаборатория' },
			]"
		/>
		<main class="workspace study stack">
			<div class="between lab-header">
				<div>
					<h1>{{ examName }} по химии</h1>
					<p class="meta">
						{{
							!variant
								? 'Тренажёр · свободный состав'
								: oge
									? '23 задания · 180 минут · 38 баллов'
									: '34 задания · 210 минут'
						}}
					</p>
				</div>
				<button
					v-if="canAuthor"
					class="import-pdf"
					type="button"
					@click="showPdfImport = true"
				>
					<span class="lucide-file-up size-4" aria-hidden="true" />
					<span class="import-name">{{ __('Import PDF Trainer') }}</span
					><span class="import-short">Импорт PDF</span>
				</button>
				<div class="exams" role="group" aria-label="Экзамен">
					<button
						v-for="code in ['ege', 'oge']"
						:key="code"
						:aria-pressed="code === exam"
						:class="{ primary: code === exam }"
						:disabled="busy"
						@click="$emit('exam', code)"
					>
						{{ code === 'oge' ? 'ОГЭ' : 'ЕГЭ' }}
					</button>
				</div>
			</div>
			<p role="alert" v-if="error && !modal" class="warn">{{ error }}</p>
			<template v-if="catalog">
				<p v-if="oge" class="meta">
					<template v-if="variant">№ 18–19 выбираются вместе. </template> №
					20–23 — решение от руки. Опыт № 23 проводят только с учителем в
					оборудованном кабинете после инструктажа.
				</p>
				<nav>
					<button
						v-for="(label, i) in ['Синтез теста', 'Эталонные образцы']"
						:key="label"
						:aria-pressed="tab === i"
						@click="tab = i"
						:disabled="busy"
					>
						<span
							:class="i ? 'lucide-test-tubes' : 'lucide-flask-conical'"
							class="size-4"
						/>{{ label }}
					</button>
				</nav>
				<template v-if="tab">
					<div class="filters">
						<select v-model="collection" aria-label="Источник">
							<option value="">Все источники</option>
							<option v-for="s of sampleSources" :key="s" :value="s">
								{{ mark(s) }} {{ s }}
							</option>
						</select>
						<input
							v-model="search"
							type="search"
							placeholder="Автор, год или номер варианта"
							aria-label="Поиск образцов"
						/>
					</div>
					<p class="meta">
						Тест сохранится в группе «Варианты {{ examName }}». Нажмите на его
						название, чтобы изменить задания, ответы, баллы и настройки.
						Исходный образец останется в Лаборатории без изменений.
					</p>
					<p v-if="!collections.length">По вашему запросу ничего не найдено.</p>
					<section
						v-for="group in collections"
						:key="group.source"
						class="stack"
					>
						<h2 :class="{ goldText: group.source === fi }">
							{{ mark(group.source) }} {{ group.source }} ·
							{{ group.rows.length }}
						</h2>
						<div class="sample-grid">
							<article
								class="panel stack"
								v-for="p in group.rows.slice(
									0,
									expanded[group.source] ? undefined : 3,
								)"
								:class="{ gold: p.source === fi }"
								:key="p.id"
							>
								<h3>{{ p.title }}</h3>
								<span class="meta"
									>Заданий · {{ p.size
									}}<template v-if="p.ready === 0">
										· Есть задания без подтверждённого ключа</template
									></span
								>
								<div class="actions">
									<button @click="preview([p.id], p)" :disabled="busy">
										Просмотр</button
									><button class="primary" :disabled="busy" @click="save(p)">
										Сохранить тест
									</button>
								</div>
							</article>
						</div>
						<button
							v-if="group.rows.length > 3"
							@click="expanded[group.source] = !expanded[group.source]"
						>
							{{
								expanded[group.source]
									? 'Свернуть'
									: 'Показать ещё · ' + (group.rows.length - 3)
							}}
						</button>
					</section>
				</template>
				<div v-else class="layout">
					<section class="stack min-w-0">
						<div ref="heading" class="synthesis">
							<select
								v-if="!selectedOnly"
								v-model="source"
								aria-label="Компоненты"
								:class="{ gold: source === fi }"
								:disabled="busy"
							>
								<option value="">
									Все компоненты · {{ fmt(volume()) }} заданий
								</option>
								<option v-for="s in sources" :key="s" :value="s">
									{{ mark(s) }} {{ s }} · {{ fmt(volume(s)) }} зад.
								</option>
							</select>
							<div class="between topic-heading">
								<div>
									<h2>№ {{ range(slot) }} · {{ topics[slot] }}</h2>
									<p class="topic-volume meta">
										<template v-if="selectedOnly"
											>В тренажёре по теме · {{ selectedCount(slot) }}</template
										>
										<template v-else-if="counts[slot].total">
											{{ quantity(slot)
											}}<template v-if="size(slot) > 1">
												по {{ size(slot) }} задания</template
											>
											<template
												v-if="
													(variant || blockSize(blockStart(slot)) === 1) &&
													(oge
														? slot < 20 && counts[slot].total
														: counts[slot].ready < counts[slot].total)
												"
											>
												· {{ fmt(counts[slot].ready) }} с подтверждёнными
												ключами</template
											>
										</template>
										<template v-else
											>В этом источнике нет заданий по теме</template
										>
									</p>
								</div>
								<button
									v-if="selectedOnly"
									:disabled="busy"
									@click="focus(slot)"
								>
									<span class="lucide-plus size-4" aria-hidden="true" />Добавить
									из банка
								</button>
								<input
									v-else
									type="search"
									v-model="query"
									placeholder="Текст или ID"
									aria-label="Найти задание в теме"
								/>
							</div>
						</div>
						<small
							v-if="query.trim() && !loading && found !== null"
							role="status"
							>Найдено · {{ fmt(found) }} из
							{{ fmt(counts[slot].total) }}</small
						>
						<p v-if="loading" role="status">Подбираем задания…</p>
						<article
							v-for="row in rows"
							:key="row.id"
							class="panel stack"
							:class="{ picked: picked(row) }"
						>
							<div class="between">
								<div>
									<strong v-if="picked(row)">✓ В составе · </strong
									><span :class="{ goldText: row.source === fi }"
										>{{ mark(row.source) }} {{ row.source }}</span
									>
									<small>{{ row.id }}</small>
								</div>
								<button
									v-if="picked(row)"
									@click="remove(row)"
									:disabled="busy"
								>
									Убрать
								</button>
								<button
									v-else
									class="primary"
									:disabled="busy"
									@click="choose(row)"
								>
									{{ variant && cart[slot] ? 'Заменить' : 'В состав' }}
								</button>
							</div>
							<Questions :items="row.items" />
						</article>
						<p
							v-if="
								counts[slot].total &&
								!loading &&
								(variant ? !rows.some((r) => !picked(r)) : !rows.length)
							"
						>
							Нет других заданий. Измените источник или поисковый запрос.
						</p>
						<button v-if="more" @click="load(true)" :disabled="loading">
							Показать ещё
						</button>
					</section>
					<aside
						ref="composition"
						class="panel"
						:class="{
							gold: allGold,
							expanded: browse,
							complete: canSave,
						}"
					>
						<div class="between meter">
							<span class="lucide-flask-conical size-5" aria-hidden="true" />
							<h2>{{ variant ? 'Состав' : 'Тренажёр' }}</h2>
							<strong role="status">{{
								variant ? total + ' из ' + maximum : 'Всего · ' + total
							}}</strong>
							<button
								v-if="total"
								class="clear"
								aria-label="Очистить состав"
								title="Очистить состав"
								:disabled="busy"
								@click="modal = 'Очистить состав?'"
							>
								<span class="lucide-trash-2 size-4" aria-hidden="true" />
							</button>
							<button
								class="browse"
								:aria-expanded="browse"
								aria-controls="topic-list"
								@click="toggleTopics"
							>
								{{ browse ? 'Свернуть' : 'Темы'
								}}<span
									:class="browse ? 'lucide-chevron-up' : 'lucide-chevron-down'"
									class="size-4"
									aria-hidden="true"
								/>
							</button>
						</div>
						<div class="mode-bar">
							<button
								role="switch"
								aria-label="Вариант"
								:aria-checked="variant"
								:disabled="busy"
								@click="toggleMode"
							>
								<span class="switch" aria-hidden="true" />Вариант
							</button>
							<button
								class="primary synthesize"
								:aria-label="variant ? variantTitle : trainerTitle"
								:disabled="busy"
								@click="openSynthesis"
							>
								<span
									class="lucide-shuffle size-4"
									aria-hidden="true"
								/>Синтезировать
							</button>
						</div>
						<div v-if="variant" class="track" aria-hidden="true">
							<div :style="{ width: (total / maximum) * 100 + '%' }" />
						</div>
						<div
							v-else-if="total"
							class="chosen"
							role="group"
							aria-label="Выбранные темы"
						>
							<button
								v-for="n in chosenTopics"
								:key="n"
								:aria-pressed="selectedOnly && slot === n"
								:disabled="busy"
								:aria-label="
									'Посмотреть № ' +
									n +
									' · ' +
									topics[n] +
									' · ' +
									selectedCount(n)
								"
								@click="focus(n, true)"
							>
								№ {{ n }} × {{ selectedCount(n) }}
							</button>
						</div>
						<div id="topic-list">
							<template v-for="(part, i) in parts" :key="i">
								<h3 class="between">
									<span>{{
										i
											? 'Часть 2 · Развёрнутый ответ'
											: 'Часть 1 · Краткий ответ'
									}}</span
									><span>{{ variant ? 'Доступно' : 'В составе' }}</span>
								</h3>
								<button
									v-for="n in part"
									:key="n"
									class="topic-line"
									:aria-pressed="slot === n"
									:aria-label="description(n)"
									:title="description(n)"
									:disabled="busy || (!counts[n].total && !selectedCount(n))"
									@click="focus(n, !variant && !counts[n].total)"
								>
									<span
										class="number"
										:class="{
											filled: !!selectedCount(n),
											gold: variant && cart[n]?.source === fi,
										}"
									>
										<span v-for="k in size(n)" :key="k">{{ n + k - 1 }}</span>
									</span>
									<span
										><span
											class="source-mark"
											v-if="variant && cart[n]"
											:class="{ goldText: cart[n].source === fi }"
											>{{ mark(cart[n].source) }} </span
										>{{ topics[n] }}</span
									>
									<b :class="{ accent: !variant && selectedCount(n) }">{{
										variant ? fmt(counts[n].total) : selectedCount(n) || '—'
									}}</b>
								</button>
							</template>
						</div>
						<div class="footer">
							<div v-if="total" class="summary">
								<small
									v-for="(count, s) in totals"
									:key="s"
									:class="{ goldText: s === fi }"
									>{{ mark(s) }} {{ s }} · {{ count }}</small
								>
							</div>
							<div class="actions">
								<button :disabled="!total || busy" @click="preview(keys)">
									Предпросмотр
								</button>
								<button
									class="primary"
									:disabled="!canSave || busy"
									@click="askTitle"
								>
									{{ variant ? 'Сохранить тест' : 'Сохранить тренажёр' }}
								</button>
							</div>
						</div>
					</aside>
				</div>
			</template>
			<p v-else-if="!error">Открываем Лабораторию…</p>
		</main>
		<StudyDialog
			v-if="modal"
			:title="modal"
			:class="{
				wide: previewRows.length,
				planning: synthesizing,
				trainer: modal === trainerTitle,
			}"
			@close="close"
		>
			<div class="stack">
				<p v-if="error" class="warn" role="alert">{{ error }}</p>
				<details v-if="synthesizing" open class="source-panel">
					<summary>
						Источники
						<span>{{ selectedSources.length }} из {{ sources.length }}</span>
					</summary>
					<fieldset class="publishers" :disabled="busy" aria-label="Источники">
						<Checkbox
							label="Все источники"
							:model-value="selectedSources.length === sources.length"
							:indeterminate="
								selectedSources.length > 0 &&
								selectedSources.length < sources.length
							"
							@update:model-value="selectedSources = $event ? [...sources] : []"
						/>
						<Checkbox
							v-for="name in sources"
							:key="name"
							:label="name"
							:model-value="selectedSources.includes(name)"
							@update:model-value="setSource(name, $event)"
						/>
					</fieldset>
				</details>
				<p
					v-if="synthesizing && !selectedSources.length"
					role="alert"
					class="warn"
				>
					Выберите хотя бы один источник.
				</p>
				<template v-if="manual">
					<p class="warn" role="alert">
						Нет подтверждённых ключей для № {{ manual.numbers.join(', ') }}.
						Ученики смогут ввести ответы. Проверить их нужно будет вручную.
					</p>
					<button
						class="primary"
						data-testid="manual-save"
						:disabled="busy"
						@click="save(manual.sample, true)"
					>
						Сохранить с ручной проверкой
					</button>
				</template>
				<template v-else-if="previewRows.length">
					<button
						v-if="sample"
						:disabled="busy"
						class="primary"
						@click="save(sample)"
					>
						Сохранить тест
					</button>
					<StudentPreview
						:maximum="maximum"
						:rows="previewRows"
						:sample="!!sample"
						:trainer="!variant && !sample"
					/>
				</template>
				<TrainerPlan
					v-else-if="modal === trainerTitle"
					:numbers="numbers"
					:topics="topics"
					:counts="synthesisCounts"
					:selection="training"
					:sources="selectedSources"
					:busy="busy"
					@synthesize="generate"
				/>
				<template v-else-if="modal === variantTitle">
					<p class="warn" v-if="selectedSources.length && !canReplace">
						Выбранные источники покрывают {{ coverage }} из
						{{ maximum }} номеров.
						<template v-if="!canFill"
							>Добавьте другие источники для полной сборки.</template
						>
					</p>
					<p>Заполнено {{ total }} из {{ maximum }}</p>
					<button
						class="primary"
						:disabled="!canFill || busy"
						@click="generate(true)"
					>
						{{ total ? 'Добавить недостающие' : variantTitle }}
					</button>
					<button
						v-if="total"
						:disabled="!canReplace || busy"
						@click="generate(false)"
					>
						Заменить всё
					</button>
				</template>
				<button v-else-if="modal === 'Очистить состав?'" @click="reset">
					Очистить состав
				</button>
				<template v-else>
					<label>Название теста<input v-model="title" maxlength="140" /></label>
					<p>
						Тест появится в общем списке. Автопроверка доступна только для
						заданий с подтверждённым ключом.
					</p>
					<button
						class="primary"
						:disabled="busy || !title.trim()"
						@click="save()"
					>
						Сохранить
					</button>
				</template>
				<button
					v-if="!previewRows.length && modal !== trainerTitle"
					@click="close"
					:disabled="busy"
				>
					Отмена
				</button>
			</div>
		</StudyDialog>
	</div>
	<ImportChemedgePdfTrainerModal v-if="canAuthor" v-model="showPdfImport" />
</template>
<script>
// App swaps its desktop and mobile layouts on resize. Keep only the current
// route visit's draft in memory, without persisting it across navigation.
const drafts = new WeakMap()
</script>
<script setup>
import {
	computed,
	ref,
	inject,
	onMounted,
	onUnmounted,
	watch,
	nextTick,
} from 'vue'
import { useRouter } from 'vue-router'
import { call, toast, Checkbox } from 'frappe-ui'
import PageHeader from '@/components/Layouts/pages/PageHeader.vue'
import ImportChemedgePdfTrainerModal from '@/components/Modals/ImportChemedgePdfTrainerModal.vue'
import StudyDialog from '@/components/Study/StudyDialog.vue'
import { resourceErrorMessage } from '@/utils/resource'
import '@/components/Study/study.css'
import Questions from './Questions.vue'
import StudentPreview from './StudentPreview.vue'
import TrainerPlan from './TrainerPlan.vue'

const props = defineProps({ exam: { type: String, default: 'ege' } })
defineEmits(['exam'])
// The route keys this component by exam. Old requests can only update the old instance.
const oge = props.exam === 'oge'
const maximum = oge ? 23 : 34
const examName = oge ? 'ОГЭ' : 'ЕГЭ'
const router = useRouter(),
	user = inject('$user')
const showPdfImport = ref(false)
const manual = ref(null)
const canAuthor = computed(
	() => user.data?.is_instructor && !window.read_only_mode,
)
const api = (method, args = {}) =>
	call(
		'lms.lms.laboratory.api.' + method,
		oge ? { ...args, exam: 'oge' } : args,
	)
const fi = 'ФИПИ'
const mark = (s) =>
	({
		ФИПИ: '★',
		'Решу ЕГЭ': '●',
		'Степенин и Дацук': '◆',
		Доронькин: '▲',
		СтатГрад: '■',
		'ЕГКР и МЦКО': '⬢',
		Добротин: '✚',
	})[s] || '•'
const catalog = ref(),
	error = ref(''),
	busy = ref(false)
const visit = router.currentRoute.value
const visitDrafts = drafts.get(visit) ?? {}
const draft = visitDrafts[props.exam] ?? {
	tab: ref(0),
	source: ref(oge ? '' : fi),
	cart: ref({}),
	variant: ref(true),
	training: ref({}),
	slot: ref(1),
	query: ref(''),
	collection: ref(''),
	search: ref(''),
	expanded: ref({}),
}
if (canAuthor.value) {
	visitDrafts[props.exam] = draft
	drafts.set(visit, visitDrafts)
}
const {
	tab,
	source,
	cart,
	slot,
	query,
	collection,
	search,
	expanded,
	variant,
	training,
} = draft
const selectedOnly = ref(false)
const variantTitle = 'Синтезировать вариант'
const trainerTitle = 'Синтезировать тренажёр'
const synthesizing = computed(() =>
	[variantTitle, trainerTitle].includes(modal.value),
)
const selectedSources = ref([])
function setSource(name, checked) {
	selectedSources.value = checked
		? [...selectedSources.value, name]
		: selectedSources.value.filter((s) => s !== name)
	error.value = ''
}
function openSynthesis() {
	selectedSources.value = [...sources.value]
	error.value = ''
	modal.value = variant.value ? variantTitle : trainerTitle
}
function toggleMode() {
	variant.value = !variant.value
	error.value = ''
	focus(blockStart(slot.value))
}
const more = ref(false),
	rows = ref([]),
	loading = ref(false),
	heading = ref()
const modal = ref(''),
	previewRows = ref([]),
	sample = ref(),
	title = ref('')
const blockStart = (n) =>
	oge ? (n === 19 ? 18 : n) : n <= 3 ? 1 : n === 30 ? 29 : n
const blockSize = (n) =>
	oge ? (n === 18 ? 2 : 1) : n === 1 ? 3 : n === 29 ? 2 : 1
const size = (n) => (variant.value ? blockSize(n) : 1)
const range = (n) => (size(n) === 1 ? n : n + '–' + (n + size(n) - 1))
const allNumbers = Array.from({ length: maximum }, (_, i) => i + 1)
const numbers = computed(() =>
	allNumbers.filter((n) => !variant.value || n === blockStart(n)),
)
const writtenStart = oge ? 20 : 29
const parts = computed(() => [
	numbers.value.filter((n) => n < writtenStart),
	numbers.value.filter((n) => n >= writtenStart),
])
const topics = computed(() => ({
	...Object.fromEntries(catalog.value.slots.map((r) => [r.slot, r.title])),
	...(oge
		? { 19: 'Расчёты по условию задачи' }
		: variant.value
			? {
					1: 'Строение атома и свойства элементов',
					29: 'Окислительно-восстановительные реакции и ионный обмен',
				}
			: {
					2: 'Периодический закон и свойства элементов',
					3: 'Степени окисления и валентность',
					30: 'Реакции ионного обмена',
				}),
}))
const sources = computed(() => [
	...(catalog.value.slots.some((r) => r.source === fi) ? [fi] : []),
	...new Set(catalog.value.slots.map((r) => r.source).filter((s) => s !== fi)),
])
const sampleSources = computed(() => [
	...new Set(catalog.value.samples.map((r) => r.source)),
])
const collections = computed(() => {
	const terms = search.value
		.toLowerCase()
		.replace(/№/g, ' ')
		.trim()
		.split(/\s+/)
	return sampleSources.value
		.filter((s) => !collection.value || s === collection.value)
		.map((source) => ({
			source,
			rows: catalog.value.samples.filter(
				(p) =>
					p.source === source &&
					terms.every((t) =>
						/^\d+$/.test(t)
							? (p.title.match(/\d+/g) || []).includes(t)
							: (source + ' ' + p.title).toLowerCase().includes(t),
					),
			),
		}))
		.filter((g) => g.rows.length)
})
const selection = computed(() =>
	variant.value
		? Object.values(cart.value)
		: Object.values(training.value).flat(),
)
const keys = computed(() =>
	selection.value.map(({ id, slot }) => (variant.value ? id : { id, slot })),
)
const selectedCount = (n) =>
	variant.value ? Number(!!cart.value[n]) : training.value[n]?.length || 0
const chosenTopics = computed(() => numbers.value.filter(selectedCount))
const picked = (row) =>
	variant.value
		? cart.value[row.slot]?.id === row.id
		: training.value[row.slot]?.some((r) => r.id === row.id)
const totals = computed(() => {
	const result = {}
	for (const r of selection.value)
		result[r.source] = (result[r.source] || 0) + size(r.slot)
	return result
})
const total = computed(() =>
	Object.values(totals.value).reduce((a, b) => a + b, 0),
)
const canSave = computed(() =>
	variant.value ? total.value === maximum : total.value > 0,
)
const allGold = computed(() => variant.value && totals.value[fi] === maximum)
const browse = ref(false)
const found = ref(null)
const fmt = new Intl.NumberFormat('ru-RU').format
const plural = new Intl.PluralRules('ru-RU')
const volume = (s) =>
	catalog.value.slots.reduce(
		(sum, r) => sum + (!s || r.source === s ? blockSize(r.slot) * r.total : 0),
		0,
	)
function countQuestions(include) {
	const result = Object.fromEntries(
		allNumbers.map((n) => [n, { total: 0, ready: 0 }]),
	)
	for (const row of catalog.value.slots) {
		if (!include(row.source)) continue
		for (let i = 0; i < blockSize(row.slot); i++) {
			result[row.slot + i].total += row.total
			result[row.slot + i].ready += row.ready
		}
	}
	return result
}
const counts = computed(() =>
	countQuestions((s) => !source.value || s === source.value),
)
const synthesisCounts = computed(() =>
	countQuestions((s) => selectedSources.value.includes(s)),
)
function quantity(n) {
	const count = counts.value[n].total
	const forms =
		size(n) > 1
			? ['блок', 'блока', 'блоков']
			: ['задание', 'задания', 'заданий']
	const form = plural.select(count)
	return fmt(count) + ' ' + forms[form === 'one' ? 0 : form === 'few' ? 1 : 2]
}
const coverage = computed(() =>
	numbers.value.reduce(
		(sum, n) => sum + (synthesisCounts.value[n].total ? size(n) : 0),
		0,
	),
)
const canFill = computed(
	() =>
		total.value < maximum &&
		numbers.value.every((n) => cart.value[n] || synthesisCounts.value[n].total),
)
const canReplace = computed(() => coverage.value === maximum)
const description = (n) =>
	'№ ' +
	range(n) +
	' · ' +
	topics.value[n] +
	' · ' +
	quantity(n) +
	' · ' +
	(!variant.value
		? 'В составе · ' + selectedCount(n)
		: cart.value[n]
			? 'Заполнено · ' + cart.value[n].source
			: 'Свободно')
let request = 0,
	timer,
	offset = 0
async function load(append = false) {
	clearTimeout(timer)
	const serial = ++request
	if (!append) {
		found.value = null
		rows.value = []
		offset = 0
		more.value = false
	}
	loading.value = true
	const selected = (variant.value && cart.value[slot.value]?.id) || ''
	try {
		if (selectedOnly.value) {
			const entries = training.value[slot.value] || []
			const page = entries
				.slice(offset, offset + 5)
				.map(({ id, slot }) => ({ id, slot }))
			const items = page.length
				? await api('preview', { keys: page, trainer: 1 })
				: []
			if (serial !== request) return
			rows.value.push(...items)
			offset += items.length
			more.value = offset < entries.length
			return
		}
		const result = await api('choices', {
			...(!variant.value && { trainer: 1 }),
			slot: slot.value,
			source: source.value,
			query: query.value,
			offset,
			selected,
		})
		if (serial !== request) return
		found.value = result.total ?? null
		rows.value.push(...result.rows)
		offset += result.rows.filter((r) => r.id !== selected).length
		more.value = result.more
	} catch (e) {
		if (serial === request) error.value = resourceErrorMessage(e)
	} finally {
		if (serial === request) loading.value = false
	}
}
watch(source, () => {
	selectedOnly.value = false
	load()
})
watch(
	query,
	() => {
		if (query.value) selectedOnly.value = false
		++request
		clearTimeout(timer)
		loading.value = true
		timer = setTimeout(() => load(), 250)
	},
	{ flush: 'sync' },
)
onUnmounted(() => {
	clearTimeout(timer)
	request++
})
const composition = ref()
async function toggleTopics() {
	browse.value = !browse.value
	if (!browse.value) return
	await nextTick()
	composition.value?.scrollIntoView?.({ block: 'start' })
}
async function focus(n, showSelected = false) {
	selectedOnly.value = showSelected
	browse.value = false
	slot.value = n
	query.value = ''

	await load()
	await nextTick()
	const el = heading.value
	if (
		el &&
		el.getBoundingClientRect().top <
			parseFloat(getComputedStyle(el).scrollMarginTop)
	)
		el.scrollIntoView?.({ block: 'start' })
}
function choose({ id, source, slot }) {
	if (!variant.value) {
		const entries = (training.value[slot] ||= [])
		entries.push({ id, source, slot })
		return
	}
	cart.value[slot] = { id, source, slot }
	focus(slot)
}
function remove(row) {
	if (!variant.value) {
		training.value[row.slot] = training.value[row.slot].filter(
			(r) => r.id !== row.id,
		)
		if (selectedOnly.value) {
			if (!selectedCount(row.slot)) selectedOnly.value = false
			load()
		}
		return
	}
	delete cart.value[slot.value]
	focus(slot.value)
}
function close() {
	if (busy.value) return
	modal.value = ''
	manual.value = null
	sample.value = null
	previewRows.value = []
	error.value = ''
}
function reset() {
	if (variant.value) cart.value = {}
	else training.value = {}
	close()
	focus(1)
}
async function run(fn) {
	if (busy.value) return
	busy.value = true
	error.value = ''
	try {
		await fn()
	} catch (e) {
		error.value = resourceErrorMessage(e)
		toast.error(error.value)
	} finally {
		busy.value = false
	}
}
function generate(keep, counts) {
	run(async () => {
		const items = await api('synthesize', {
			keys: keep ? keys.value : [],
			...(!variant.value && { counts }),
			selected_sources: selectedSources.value,
		})
		if (variant.value)
			cart.value = Object.fromEntries(items.map((r) => [r.slot, r]))
		else {
			const grouped = {}
			for (const r of items) (grouped[r.slot] ||= []).push(r)
			training.value = grouped
			slot.value = items[0].slot
		}
		modal.value = ''
		await focus(slot.value, !variant.value)
	})
}
function preview(ids, p) {
	run(async () => {
		previewRows.value = await api('preview', {
			keys: ids,
			...(!p && !variant.value && { trainer: 1 }),
		})
		sample.value = p
		modal.value = p ? p.source + ' · ' + p.title : 'Глазами ученика'
	})
}
function askTitle() {
	const banks = Object.keys(totals.value)
	title.value =
		examName +
		' по химии · ' +
		(banks.length === 1 ? banks[0] : 'Разные источники') +
		(variant.value ? ' · Вариант · ' : ' · Тренажёр · ') +
		new Date().toLocaleDateString('ru-RU')
	modal.value = variant.value ? 'Сохранить тест' : 'Сохранить тренажёр'
}
function save(p, allowManual = false) {
	run(async () => {
		const args = p
			? { sample: p.id, keys: [] }
			: {
					keys: keys.value,
					title: title.value,
					...(!variant.value && { trainer: 1 }),
				}
		const result = await api(
			'create',
			allowManual ? { ...args, allow_manual: 1 } : args,
		)
		if (result.manual?.length) {
			manual.value = { numbers: result.manual, sample: p }
			modal.value = 'Ручная проверка'
			return
		}
		toast.success('Тест добавлен в общий список')
		await router.push({ name: 'Quizzes', query: { group: result.group } })
	})
}
onMounted(() => {
	if (!canAuthor.value) return router.replace({ name: 'Courses' })
	run(async () => {
		catalog.value = await api('catalog')
		await load()
	})
})
</script>
<style scoped>
.import-pdf {
	order: 1;
	margin-left: auto;
}
.import-short {
	display: none;
}
.exams {
	display: flex;
	gap: 8px;
}
.lab {
	background: var(--surface-gray-1);
}
nav,
.actions,
.filters,
.summary {
	display: flex;
	gap: 10px;
	flex-wrap: wrap;
}
nav {
	border-bottom: 1px solid #d6e2e8;
}
.lab button,
.lab select,
.lab input {
	border: 1px solid #bed3dc;
	border-radius: 10px;
	padding: 9px 12px;
	font-size: 14px;
	min-width: 0;
	background: var(--surface-base);
	color: var(--ink-gray-9);
	height: auto;
}
.lab button {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	font-weight: 550;
}
.lab button:disabled {
	opacity: 0.55;
	cursor: not-allowed;
}
.lab button:hover:not(:disabled) {
	box-shadow: 0 0 0 2px #16acb55c;
}
.lab select {
	appearance: auto;
	padding-right: 10px;
}
.lab .primary,
.number.filled {
	background: #087985;
	color: white;
	border-color: #087985;
}
.lab nav button {
	border: 0;
	border-bottom: 3px solid transparent;
	border-radius: 0;
	background: none;
}
.lab nav [aria-pressed='true'] {
	color: #087985;
	border-color: #087985;
}
label select,
label input {
	display: block;
	width: 100%;
	margin-top: 5px;
}
.layout,
.synthesis,
.sample-grid {
	display: grid;
	align-items: start;
	gap: 16px;
}
.layout {
	grid-template-columns: minmax(0, 1fr) clamp(350px, 32%, 405px);
}
.synthesis {
	grid-template-columns: minmax(0, 1fr);
	gap: 10px;
	align-items: stretch;
	scroll-margin-top: calc(var(--header-frame-h, 3rem) + 10px);
}
.sample-grid {
	grid-template-columns: repeat(auto-fit, minmax(min(290px, 100%), 1fr));
	align-items: stretch;
}
.sample-grid .actions {
	margin-top: auto;
}
.sample-grid button,
.filters > * {
	flex: 1;
}

.lab .panel {
	background: var(--surface-base);
}

.topic-heading > div {
	flex: 1 1 270px;
}
.topic-heading input {
	flex: 1 1 150px;
	max-width: 215px;
}
.topic-volume {
	margin-top: 3px;
}
.lab article small {
	display: inline;
	margin-left: 10px;
}
.lab article > .between {
	border-bottom: 1px solid var(--outline-gray-2);
	padding-bottom: 12px;
}
.lab article > .between button {
	padding: 7px 12px;
}
.lab aside.panel {
	position: sticky;
	top: calc(var(--header-frame-h, 3rem) + 10px);
	display: flex;
	flex-direction: column;
	max-height: max(360px, 100dvh - 210px);
	padding: 0;
}
.lab .meter {
	padding: 14px 16px 10px;
	color: #087985;
	gap: 8px;
	flex-wrap: nowrap;
}
.meter strong {
	margin-left: auto;
	font-variant-numeric: tabular-nums;
}
.lab .clear,
.lab .browse {
	padding: 5px;
	border: 0;
	background: none;
	color: inherit;
}
.lab .browse {
	display: none;
}
.source-panel {
	border: 1px solid var(--outline-gray-2);
	border-radius: 10px;
	padding: 0 14px;
}
.source-panel summary {
	padding: 10px 0;
	cursor: pointer;
	font-weight: 600;
}
.source-panel summary span {
	float: right;
	color: var(--ink-gray-6);
	font-weight: 400;
}
.publishers {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 10px;
	padding: 2px 0 14px;
	min-width: 0;
}
.chosen {
	display: flex;
	gap: 6px;
	padding: 2px 12px 8px;
	overflow-x: auto;
	flex: none;
}
.lab .chosen button {
	flex: none;
	padding: 6px 10px;
	font-size: 13px;
}
.lab .chosen button[aria-pressed='true'] {
	color: var(--ink-teal-7);
	border-color: currentColor;
	background: var(--surface-teal-1);
}
/* The tutor theme overrides the background of Frappe UI's checked controls. */
.lab .publishers :deep([data-slot='control']:is(:checked, :indeterminate)) {
	background-color: var(--ink-teal-7);
}
.mode-bar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	padding: 0 14px 10px;
	gap: 6px;
}
.lab [role='switch'] {
	border: 0;
	background: transparent;
	padding: 8px 0;
}
.switch {
	display: flex;
	align-items: center;
	background: var(--surface-gray-4);
	border-radius: 20px;
	width: 34px;
	height: 20px;
	padding: 3px;
}
.switch::before {
	content: '';
	width: 14px;
	height: 14px;
	border-radius: 50%;
	background: var(--surface-base);
}
[aria-checked='true'] .switch {
	background: var(--ink-teal-7);
	justify-content: flex-end;
}
.lab .synthesize {
	padding: 8px 10px;
}
.study.dialog.planning {
	width: min(650px, calc(100vw - 24px));
}
.study.dialog.trainer[open],
.trainer > .stack {
	display: flex;
	flex-direction: column;
}
.trainer > .stack {
	min-height: 0;
	gap: 10px;
}
.trainer .source-panel {
	flex: none;
}
.track {
	height: 4px;
	background: var(--surface-gray-2);
	margin: 0 16px;
	flex: none;
	border-radius: 4px;
}
.track div {
	height: 100%;
	background: #087985;
	border-radius: inherit;
}
#topic-list {
	overflow-y: auto;
	overscroll-behavior: contain;
	margin-top: 10px;
	scroll-padding-top: 42px;
}
#topic-list h3 {
	position: sticky;
	top: 0;
	padding: 10px 14px;
	background: var(--surface-gray-2);
	font-size: 12px;
	color: var(--ink-gray-6);
	gap: 4px;
}
.lab .topic-line {
	display: grid;
	grid-template-columns: 64px minmax(0, 1fr) auto;
	gap: 9px;
	width: 100%;
	padding: 8px 14px;
	align-items: center;
	text-align: left;
	border: 0;
	border-bottom: 1px solid var(--outline-gray-2);
	border-radius: 0;
	font: inherit;
	font-size: 13px;
	font-variant-numeric: tabular-nums;
	background: transparent;
}
.topic-line b {
	font-weight: 550;
	color: var(--ink-gray-6);
}
.lab .topic-line:hover:not(:disabled),
.lab .topic-line[aria-pressed='true'] {
	background: #e8f6f5;
	color: #056570;
	box-shadow: none;
}
.lab .topic-line[aria-pressed='true'] {
	box-shadow: inset 3px 0 #087985;
	font-weight: 600;
}
.source-mark {
	margin-right: 4px;
}
.number {
	display: flex;
	justify-self: start;
	min-width: 32px;
	align-items: center;
	justify-content: center;
	border: 1px dashed #9ab0b9;
	border-radius: 7px;
	height: 29px;
	font-weight: 550;
}
.number span {
	min-width: 20px;
	text-align: center;
	line-height: 1.15;
}
.number span + span {
	border-left: 1px solid currentColor;
}
.number.filled {
	border-style: solid;
}
.lab .gold,
.gold .meter {
	background: #fff7df;
	color: #714807;
	border-color: #deb65d;
}
.lab .goldText {
	color: #946510;
}
.lab .number.gold,
.gold .primary,
.gold .track div {
	background: #f6cb60;
	color: #523102;
	border-color: #c69024;
}
.lab .picked {
	border-color: #16acb5;
	box-shadow: inset 3px 0 #16acb5;
}
.footer {
	padding: 12px 14px;
	border-top: 1px solid var(--outline-gray-2);
}
.footer .actions {
	flex-wrap: nowrap;
}
.footer button {
	flex: 1;
	padding-inline: 4px;
}
.summary {
	margin-bottom: 10px;
	gap: 4px 12px;
}
.study.dialog.wide {
	width: min(840px, 95vw);
}
@media (max-width: 900px) {
	.layout {
		grid-template-columns: minmax(0, 1fr);
	}
	.lab aside.panel {
		grid-row: 1;
		max-height: calc(100dvh - var(--header-frame-h, 3rem) - 12px);
		scroll-margin-top: var(--header-frame-h, 3rem);
		z-index: 3;
		top: var(--header-frame-h, 3rem);
	}
	.layout:has(.complete) .synthesis {
		scroll-margin-top: calc(var(--header-frame-h, 3rem) + 182px);
	}
	.layout:has(.chosen) .synthesis {
		scroll-margin-top: calc(var(--header-frame-h, 3rem) + 222px);
	}
	.lab .meter {
		padding: 6px 12px;
	}
	.lab .browse {
		display: inline-flex;
	}
	aside:not(.expanded) :is(#topic-list, .summary),
	aside:not(.expanded):not(.complete) .footer {
		display: none;
	}
	.track {
		margin: 0;
	}
	#topic-list {
		margin-top: 0;
	}
	.synthesis {
		scroll-margin-top: calc(var(--header-frame-h, 3rem) + 118px);
	}
}
@media (max-width: 620px) {
	.lab-header > div:first-child {
		flex-basis: 100%;
	}
	.lab .lab-header {
		gap: 8px;
	}
	.import-short {
		display: inline;
	}
	.import-name {
		display: none;
	}
	.publishers {
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 12px 6px;
	}
	.source-panel {
		padding: 0 10px;
	}
	.study.dialog.trainer {
		max-height: calc(100dvh - 24px);
		padding-bottom: 14px;
	}
	.lab .topic-heading > div {
		flex-basis: 180px;
	}
	.lab .topic-heading button {
		font-size: 13px;
		padding: 8px;
	}

	.study.workspace {
		padding: 14px 12px 72px;
	}
	.lab nav button {
		padding: 8px 2px;
		font-size: 13px;
	}
	.lab nav {
		gap: 12px;
	}
	.lab .topic-line {
		padding: 8px 10px;
	}
	.lab article.panel {
		padding: 12px;
	}
	.lab .topic-heading input {
		max-width: none;
	}
	.lab .synthesis,
	.filters {
		display: grid;
		grid-template-columns: minmax(0, 1fr);
	}
	.lab .footer {
		padding: 10px;
	}
	.lab .footer button {
		font-size: 13px;
	}
	.lab .meter {
		gap: 5px;
	}
	.lab .meter h2 {
		font-size: 16px;
	}
}
@media (max-width: 360px) {
	.lab .meter > span,
	.lab .synthesize span {
		display: none;
	}
	.lab .meter {
		padding-inline: 8px;
	}
	.lab .meter h2,
	.lab .meter strong {
		font-size: 14px;
	}
	.lab nav {
		gap: 6px;
	}
	.lab nav button {
		font-size: 12px;
	}
}
@media (max-height: 680px) {
	.trainer .publishers {
		max-height: 96px;
		overflow-y: auto;
	}
	.trainer > .stack {
		gap: 4px;
	}
	.trainer :deep(header.between) {
		padding-block: 6px;
	}
}
</style>
