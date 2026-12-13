<template>
	<div class="lab study h-full overflow-y-auto">
		<PageHeader
			:breadcrumbs="[
				{ label: 'Тесты', route: { name: 'Quizzes' } },
				{ label: 'Лаборатория' },
			]"
		/>
		<main class="workspace study stack">
			<div class="between">
				<div>
					<h1>Лаборатория</h1>
					<p class="meta">ЕГЭ по химии · 34 задания · 210 минут</p>
				</div>
				<button v-if="canAuthor" type="button" @click="showPdfImport = true">
					<span class="lucide-file-up size-4" aria-hidden="true" />
					{{ __('Import PDF Trainer') }}
				</button>
			</div>
			<p v-if="progress && !modal" role="status" class="progress">
				{{ progress }}
			</p>
			<p role="alert" v-if="error && !modal" class="warn">{{ error }}</p>
			<template v-if="catalog">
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
						Эталон сохраняется в общий список без редактирования. В первой части
						ответы проверяются автоматически, во второй ученик прикрепляет
						решение от руки.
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
									expanded[group.source] ? undefined : 3
								)"
								:class="{ gold: p.source === fi }"
								:key="p.id"
							>
								<h3>{{ p.title }}</h3>
								<span class="meta"
									>Заданий · {{ p.size
									}}<template v-if="p.ready === 0">
										· Проверим ключи при сохранении</template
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
						<div class="panel synthesis">
							<div class="stack">
								<h2>Автоматический синтез</h2>
								<label
									>Компоненты<select
										v-model="source"
										:class="{ gold: source === fi }"
										:disabled="busy"
									>
										<option value="">
											Все компоненты · {{ fmt(volume()) }} заданий
										</option>
										<option v-for="s in sources" :key="s" :value="s">
											{{ mark(s) }} {{ s }} · {{ fmt(volume(s)) }} зад.
										</option>
									</select></label
								>
							</div>
							<div class="stack">
								<button
									class="primary"
									:disabled="busy || (!canFill && !canReplace)"
									@click="total ? (modal = 'Синтез теста') : generate(false)"
								>
									Синтезировать тест
								</button>
								<button @click="tab = 1" :disabled="busy">
									Выбрать готовый тест
								</button>
							</div>
							<p v-if="!canReplace" class="meta">
								Банк покрывает {{ coverage(source) }} из 34 номеров. Для полной
								сборки выберите все компоненты.
							</p>
						</div>
						<div class="panel stack" ref="heading">
							<div class="between topic-heading">
								<h2>№ {{ range(slot) }} · {{ topics[slot] }}</h2>
								<button
									class="browse"
									:aria-expanded="browse"
									aria-controls="topic-list"
									@click="browse = !browse"
								>
									<span class="lucide-list size-4" aria-hidden="true" />{{
										browse ? 'Свернуть темы' : 'Все темы'
									}}
								</button>
							</div>
							<div class="topic-volume">
								<strong>{{ quantity(slot) }}</strong>
								<span v-if="size(slot) > 1">по {{ size(slot) }} задания</span>
								<span v-if="counts[slot].total"
									>Без ожидания · {{ readyCount(slot) }}</span
								>
								<span v-else>В этом источнике нет заданий по теме</span>
							</div>
							<div v-show="browse" id="topic-list">
								<p class="meta">
									№ 1–3 и 29–30 считаются блоками. В колонке «Без ожидания» —
									задания, для которых не нужно рассчитывать ключи.
								</p>
								<div class="topic-line topic-labels">
									<span>№</span><span>Тема</span><span>Всего</span
									><span>Без ожидания</span>
								</div>
								<template v-for="(part, i) in parts" :key="i">
									<h3>
										Часть {{ i + 1 }} ·
										{{ i ? 'Развёрнутый ответ' : 'Краткий ответ' }}
									</h3>
									<button
										v-for="n in part"
										:key="n"
										class="topic-line"
										:aria-pressed="slot === n"
										:disabled="busy || !counts[n].total"
										@click="focus(n)"
									>
										<span>{{ range(n) }}</span><span>{{ topics[n] }}</span
										><b>{{ fmt(counts[n].total) }}</b
										><span>{{ readyCount(n) }}</span>
									</button>
								</template>
							</div>
							<input
								type="search"
								v-model="query"
								placeholder="Тема, текст или ID"
								aria-label="Найти задание"
							/>
							<small
								v-if="query.trim() && !loading && found !== null"
								role="status"
								>Найдено · {{ fmt(found) }} из
								{{ fmt(counts[slot].total) }}</small
							>
						</div>
						<p v-if="loading" role="status">Подбираем задания…</p>
						<article
							v-for="row in rows"
							:key="row.id"
							class="panel stack"
							:class="{ picked: cart[slot]?.id === row.id }"
						>
							<div class="between">
								<div>
									<strong v-if="cart[slot]?.id === row.id"
										>✓ В составе · </strong
									><span :class="{ goldText: row.source === fi }"
										>{{ mark(row.source) }} {{ row.source }}</span
									>
									<small>{{ row.id }}</small>
								</div>
								<div class="actions" v-if="cart[slot]?.id === row.id">
									<button @click="replacing = !replacing" :disabled="busy">
										{{ replacing ? 'Отмена' : 'Заменить' }}</button><button
										@click="remove"
										:disabled="busy"
									>
										Убрать
									</button>
								</div>
								<button
									v-else
									class="primary"
									:disabled="busy"
									@click="choose(row)"
								>
									{{ cart[slot] ? 'Заменить' : 'В состав' }} № {{ range(slot) }}
								</button>
							</div>
							<Questions
								v-if="!replacing || cart[slot]?.id !== row.id"
								:items="row.items"
							/>
						</article>
						<p
							v-if="
								counts[slot].total &&
								!loading &&
								!rows.some((r) => r.id !== cart[slot]?.id)
							"
						>
							Нет других заданий. Измените источник или поисковый запрос.
						</p>
						<button v-if="more" @click="load(true)" :disabled="loading">
							Показать ещё
						</button>
					</section>
					<aside class="panel stack" :class="{ gold: allGold }">
						<div class="between meter">
							<svg
								width="48"
								height="50"
								viewBox="0 0 48 52"
								aria-hidden="true"
							>
								<defs>
									<clipPath id="liquid">
										<path d="M19 5v16L4 46h40L29 21V5Z" />
									</clipPath>
								</defs>
								<rect
									clip-path="url(#liquid)"
									x="0"
									:y="46 - (total * 41) / 34"
									width="48"
									height="46"
									fill="currentColor"
									opacity=".55"
								/>
								<path
									d="M15 5h18M19 5v16L4 46h40L29 21V5M12 34h7m-10 6h7"
									fill="none"
									stroke="currentColor"
									stroke-width="2.5"
									stroke-linejoin="round"
								/>
							</svg>
							<h2>Состав</h2>
							<strong>{{ Math.round((total * 100) / 34) }}%</strong>
						</div>
						<small role="status"
							>✓ Заполнено {{ total }} · Свободно {{ 34 - total }}</small
						>
						<button class="mobile-topics" :disabled="busy" @click="showTopics">
							Все темы и количество заданий
						</button>
						<div v-for="(part, i) in parts" :key="i">
							<small>{{
								i ? 'Часть 2 · Развёрнутый ответ' : 'Часть 1 · Краткий ответ'
							}}</small>
							<div class="slots" :class="{ second: i }">
								<button
									v-for="n in part"
									:key="n"
									:aria-pressed="slot === n"
									:aria-label="description(n)"
									:title="description(n)"
									:class="{ filled: !!cart[n], gold: cart[n]?.source === fi }"
									:style="{ gridColumn: 'span ' + size(n) }"
									:disabled="busy"
									@click="focus(n)"
								>
									<span v-for="k in size(n)" :key="k">{{ n + k - 1 }}</span><i
										v-if="cart[n]"
										aria-hidden="true"
										>{{ mark(cart[n].source) }}</i
									>
								</button>
							</div>
						</div>
						<div class="summary">
							<small
								v-for="(count, s) in totals"
								:key="s"
								:class="{ goldText: s === fi }"
								>{{ mark(s) }} {{ s }} · {{ count }}</small
							>
						</div>
						<button :disabled="!total || busy" @click="preview(keys)">
							Предпросмотр
						</button>
						<button
							class="primary"
							:disabled="total !== 34 || busy"
							@click="askTitle"
						>
							Сохранить тест
						</button>
						<button
							v-if="total"
							:disabled="busy"
							@click="modal = 'Очистить состав?'"
						>
							Очистить состав
						</button>
					</aside>
				</div>
			</template>
			<p v-else-if="!error">Открываем Лабораторию…</p>
		</main>
		<StudyDialog
			v-if="modal"
			:title="modal"
			:class="{ wide: previewRows.length }"
			@close="close"
		>
			<div class="stack">
				<p v-if="progress" role="status" class="progress">{{ progress }}</p>
				<p v-if="error" class="warn" role="alert">{{ error }}</p>
				<template v-if="previewRows.length">
					<button
						v-if="sample"
						:disabled="busy"
						class="primary"
						@click="save(sample)"
					>
						Сохранить тест без редактирования
					</button>
					<Questions
						v-for="row in previewRows"
						:key="row.id"
						:items="row.items"
					/>
				</template>
				<template v-else-if="modal === 'Синтез теста'">
					<p>Заполнено {{ total }} из 34</p>
					<button
						class="primary"
						:disabled="!canFill || busy"
						@click="generate(true)"
					>
						Добавить недостающие
					</button>
					<button :disabled="!canReplace || busy" @click="generate(false)">
						Заменить всё
					</button>
				</template>
				<button v-else-if="modal === 'Очистить состав?'" @click="reset">
					Очистить состав
				</button>
				<template v-else>
					<label>Название теста<input v-model="title" maxlength="140" /></label>
					<p>
						Тест появится в общем списке. № 1–28 — автопроверка, № 29–34 —
						решение от руки.
					</p>
					<button
						class="primary"
						:disabled="busy || !title.trim()"
						@click="save()"
					>
						Сохранить
					</button>
				</template>
				<button @click="close" :disabled="busy">
					{{ previewRows.length ? 'Закрыть' : 'Отмена' }}
				</button>
			</div>
		</StudyDialog>
	</div>
	<ImportChemedgePdfTrainerModal v-if="canAuthor" v-model="showPdfImport" />
</template>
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
import { call, toast } from 'frappe-ui'
import PageHeader from '@/components/Layouts/pages/PageHeader.vue'
import ImportChemedgePdfTrainerModal from '@/components/Modals/ImportChemedgePdfTrainerModal.vue'
import StudyDialog from '@/components/Study/StudyDialog.vue'
import { resourceErrorMessage } from '@/utils/resource'
import '@/components/Study/study.css'
import Questions from './Questions.vue'

const router = useRouter(),
	user = inject('$user')
const showPdfImport = ref(false)
const progress = ref('')
let stopped = false
onUnmounted(() => {
	stopped = true
})
const canAuthor = computed(
	() => user.data?.is_instructor && !window.read_only_mode
)
const api = (method, args = {}) =>
	call('lms.lms.laboratory.api.' + method, args)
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
	busy = ref(false),
	tab = ref(0)
const source = ref(fi),
	cart = ref({}),
	slot = ref(1),
	query = ref(''),
	more = ref(false),
	rows = ref([]),
	loading = ref(false),
	replacing = ref(false),
	heading = ref()
const collection = ref(''),
	search = ref(''),
	expanded = ref({})
const modal = ref(''),
	previewRows = ref([]),
	sample = ref(),
	title = ref('')
const size = (n) => (n === 1 ? 3 : n === 29 ? 2 : 1)
const range = (n) => (size(n) === 1 ? n : n + '–' + (n + size(n) - 1))
const numbers = Array.from({ length: 34 }, (_, i) => i + 1).filter(
	(n) => ![2, 3, 30].includes(n)
)
const parts = [numbers.filter((n) => n < 29), numbers.filter((n) => n >= 29)]
const topics = computed(() => ({
	...Object.fromEntries(catalog.value.slots.map((r) => [r.slot, r.title])),
	1: 'Строение атома и свойства элементов',
	29: 'Окислительно-восстановительные реакции и ионный обмен',
}))
const sources = computed(() => [
	fi,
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
							: (source + ' ' + p.title).toLowerCase().includes(t)
					)
			),
		}))
		.filter((g) => g.rows.length)
})
const keys = computed(() => Object.values(cart.value).map((r) => r.id))
const totals = computed(() => {
	const result = {}
	for (const r of Object.values(cart.value))
		result[r.source] = (result[r.source] || 0) + size(r.slot)
	return result
})
const total = computed(() =>
	Object.values(totals.value).reduce((a, b) => a + b, 0)
)
const allGold = computed(() => totals.value[fi] === 34)
const browse = ref(false)
const found = ref(null)
const fmt = new Intl.NumberFormat('ru-RU').format
const plural = new Intl.PluralRules('ru-RU')
const volume = (s) =>
	catalog.value.slots.reduce(
		(sum, r) => sum + (!s || r.source === s ? size(r.slot) * r.total : 0),
		0
	)
const counts = computed(() => {
	const result = Object.fromEntries(
		numbers.map((n) => [n, { total: 0, ready: 0 }])
	)
	for (const row of catalog.value.slots) {
		if (source.value && source.value !== row.source) continue
		result[row.slot].total += row.total
		result[row.slot].ready += row.ready
	}
	return result
})
function readyCount(n) {
	const ready = counts.value[n].ready
	return Number.isFinite(ready) ? fmt(ready) : '—'
}
function quantity(n) {
	const count = counts.value[n].total
	const forms =
		size(n) > 1
			? ['блок', 'блока', 'блоков']
			: ['задание', 'задания', 'заданий']
	const form = plural.select(count)
	return fmt(count) + ' ' + forms[form === 'one' ? 0 : form === 'few' ? 1 : 2]
}
const available = (n, s) =>
	catalog.value.slots.some((r) => r.slot === n && (!s || s === r.source))
const coverage = (s) =>
	numbers.reduce((sum, n) => sum + (available(n, s) ? size(n) : 0), 0)
const canFill = computed(
	() =>
		total.value < 34 &&
		numbers.every((n) => cart.value[n] || available(n, source.value))
)
const canReplace = computed(() => coverage(source.value) === 34)
const description = (n) =>
	'№ ' +
	range(n) +
	' · ' +
	topics.value[n] +
	' · ' +
	quantity(n) +
	' · ' +
	(cart.value[n] ? 'Заполнено · ' + cart.value[n].source : 'Свободно')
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
	const selected = cart.value[slot.value]?.id || ''
	try {
		const result = await api('choices', {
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
watch(source, () => load())
watch(
	query,
	() => {
		++request
		clearTimeout(timer)
		loading.value = true
		timer = setTimeout(() => load(), 250)
	},
	{ flush: 'sync' }
)
onUnmounted(() => {
	clearTimeout(timer)
	request++
})
async function showTopics() {
	browse.value = true
	await nextTick()
	heading.value?.scrollIntoView?.({ block: 'start' })
}
async function focus(n) {
	browse.value = false
	slot.value = n
	query.value = ''
	replacing.value = false
	await load()
	await nextTick()
	heading.value?.scrollIntoView?.({ block: 'start' })
}
function choose({ id, source, slot }) {
	cart.value[slot] = { id, source, slot }
	focus(slot)
}
function remove() {
	delete cart.value[slot.value]
	focus(slot.value)
}
function close() {
	if (busy.value) return
	modal.value = ''
	sample.value = null
	previewRows.value = []
	error.value = ''
}
function reset() {
	cart.value = {}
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
function generate(keep) {
	run(async () => {
		const items = await api('synthesize', {
			keys: keep ? keys.value : [],
			source: source.value,
		})
		cart.value = Object.fromEntries(items.map((r) => [r.slot, r]))
		modal.value = ''
		await focus(slot.value)
	})
}
function preview(ids, p) {
	run(async () => {
		previewRows.value = await api('preview', { keys: ids })
		sample.value = p
		modal.value = p ? p.source + ' · ' + p.title : 'Предпросмотр'
	})
}
function askTitle() {
	const banks = Object.keys(totals.value)
	title.value =
		'ЕГЭ по химии · ' +
		(banks.length === 1 ? banks[0] : 'Разные источники') +
		' · Вариант · ' +
		new Date().toLocaleDateString('ru-RU')
	modal.value = 'Сохранить тест'
}
function save(p) {
	run(async () => {
		const args = p
			? { sample: p.id, keys: [] }
			: { keys: keys.value, title: title.value }
		let result = await api('create', args)
		try {
			while (result.pending) {
				progress.value = `Проверяем ответы. Осталось ${result.pending} из ${result.total} заданий.`
				await new Promise((resolve) => setTimeout(resolve, 5000))
				if (stopped) return
				result = await api('create', { ...args, waiting: 1 })
			}
		} finally {
			progress.value = ''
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
.progress {
	position: sticky;
	top: 8px;
	z-index: 4;
	padding: 12px;
	border-radius: 10px;
	background: var(--surface-gray-2);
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
.lab .primary,
.slots .filled {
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
	grid-template-columns: minmax(0, 1fr) 310px;
}
.synthesis {
	grid-template-columns: minmax(0, 1fr) 220px;
	align-items: end;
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
aside {
	position: sticky;
	top: 10px;
	max-height: calc(100dvh - 26px);
	overflow: auto;
}
.meter {
	background: #e5f7f6;
	color: #056570;
	border-radius: 12px;
	padding: 10px;
}
.slots {
	display: grid;
	grid-template-columns: repeat(7, minmax(0, 1fr));
	gap: 6px;
	margin-top: 8px;
}
.slots.second {
	grid-template-columns: repeat(6, minmax(0, 1fr));
}
.slots button {
	padding: 8px 0 3px;
	position: relative;
	gap: 0;
	border: 1px dashed #829aa6;
	font-size: 13px;
}
.slots span {
	flex: 1;
}
.slots span + span {
	border-left: 1px solid currentColor;
}
.slots i {
	position: absolute;
	top: 1px;
	right: 3px;
	font: 9px/1 sans-serif;
}
.slots .filled {
	border-style: solid;
}
.slots .filled:before {
	content: '✓';
	position: absolute;
	top: 1px;
	left: 2px;
	font: 10px/1 sans-serif;
}
.slots [aria-pressed='true'] {
	outline: 2px solid #304f79;
	outline-offset: 1px;
}
.lab .gold,
.gold .meter {
	background: #fff3cb;
	color: #714807;
	border-color: #d6a53a;
}
.lab .goldText {
	color: #946510;
}
.slots .gold,
.gold .primary {
	background: #f6cb60;
	color: #523102;
	border-color: #c69024;
}
.lab .picked {
	border: 2px solid #16acb5;
}
.topic-heading h2 {
	flex: 1 1 240px;
	min-width: 0;
}
.lab .browse,
.topic-volume strong {
	color: #087985;
}
.topic-volume {
	display: flex;
	gap: 6px;
	flex-wrap: wrap;
	align-items: baseline;
	font-size: 14px;
}
.topic-volume strong {
	font-size: 18px;
}
.topic-volume span:last-child {
	margin-left: auto;
	color: var(--ink-gray-7);
}
#topic-list {
	border: 1px solid #bed3dc;
	border-radius: 12px;
	overflow: hidden;
}
#topic-list p,
#topic-list h3 {
	padding: 10px;
	font-size: 13px;
}
#topic-list h3 {
	background: var(--surface-gray-2);
}
.lab .topic-line {
	display: grid;
	grid-template-columns: 44px minmax(0, 1fr) 54px 100px;
	gap: 6px;
	width: 100%;
	padding: 10px;
	align-items: center;
	text-align: left;
	border: 0;
	border-top: 1px solid #bed3dc55;
	border-radius: 0;
	font-variant-numeric: tabular-nums;
}
.topic-line > :nth-child(n + 3) {
	text-align: right;
}
.topic-line > :last-child {
	color: #087985;
}
.topic-labels {
	font-size: 12px;
	color: var(--ink-gray-7);
}
.lab .topic-line[aria-pressed='true'],
.lab .topic-line:hover:not(:disabled):is(button) {
	background: #e5f7f6;
	color: #056570;
	box-shadow: none;
}
@media (max-width: 620px) {
	.lab .topic-line {
		font-size: 12px;
		grid-template-columns: 2.8em minmax(0, 1fr) 3em 4.9em;
		gap: 3px;
		padding: 8px 4px;
		overflow-wrap: anywhere;
	}
	.topic-volume span:last-child {
		width: 100%;
	}
}
.wide {
	width: min(840px, 95vw);
}
@media (max-width: 1100px) {
	.synthesis {
		grid-template-columns: 1fr;
	}
}
.lab .mobile-topics {
	display: none;
}
@media (max-width: 900px) {
	.lab .mobile-topics {
		display: inline-flex;
		color: #087985;
	}
	.layout {
		grid-template-columns: minmax(0, 1fr);
	}
	aside {
		position: static;
		grid-row: 1;
		max-height: none;
	}
	.lab nav button {
		padding: 8px 2px;
		font-size: 13px;
	}
	.filters {
		display: grid;
		grid-template-columns: minmax(0, 1fr);
	}
}
</style>
