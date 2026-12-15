<template>
	<div
		v-if="admin && route.query.overview === '1'"
		class="h-full overflow-y-auto"
	>
		<Button class="m-4" @click="router.push({ name: 'Statistics' })"
			>← Статистика учеников</Button
		>
		<Statistics />
	</div>
	<div v-else class="flex h-full min-w-0 flex-col overflow-y-auto">
		<PageHeader :breadcrumbs="crumbs">
			<template #actions>
				<Button
					v-if="admin && list"
					@click="router.push({ query: { overview: '1' } })"
					>Обзор школы</Button
				>
				<Button v-if="list" @click="router.push({ name: 'HomeworkExecution' })"
					>Домашние работы</Button
				>
			</template>
		</PageHeader>
		<main class="study workspace stack">
			<p v-if="!user.data">Войдите, чтобы посмотреть свои результаты.</p>
			<template v-else>
				<div class="between" :class="{ 'roster-header': list }">
					<div v-if="list">
						<h1>Статистика учеников</h1>
						<small>Доля верных ответов за последние 5 проверенных тестов</small>
					</div>
					<h1 v-else-if="comparison">Сравнение тестов</h1>
					<h1 v-else class="inline-row">
						<StudentAvatar
							:name="data.student?.first_name"
							:stars="data.stars"
						/>
						{{ staff ? data.student?.first_name : 'Моя статистика' }}
					</h1>
					<input
						v-if="list"
						class="field"
						placeholder="Найти ученика"
						aria-label="Найти ученика"
						type="search"
						v-model="search"
					/>
					<div class="inline-row filters">
						<Button v-if="staff && !comparison" class="import-trigger" variant="solid" @click="importing = true">
							<template #prefix><span class="lucide-file-up size-4" /></template>
							Импорт с ИИ
						</Button>
						<select class="field" aria-label="Группа тестов" v-model="group">
							<option value="">Все тесты</option>
							<option v-for="g in data.groups" :key="g.name" :value="g.name">
								{{ g.title }}
							</option>
						</select>
						<select
							v-if="comparison"
							class="field"
							v-model="oldest"
							aria-label="Порядок дат"
						>
							<option :value="0">Сначала новые</option>
							<option :value="1">Сначала старые</option>
						</select>
					</div>
				</div>
				<div v-if="list" class="activity-tabs">
					<button :aria-pressed="!inactive" @click="inactive = false">
						Активные
					</button>
					<button :aria-pressed="inactive" @click="inactive = true">
						Без активности за месяц
					</button>
				</div>
				<p v-if="error" role="alert" class="error">
					{{ error }} <button class="link" @click="load()">Обновить</button>
				</p>
				<p v-else-if="loading && !items.length">Загрузка…</p>
				<template v-if="list">
					<div class="roster" v-if="items.length">
						<button
							v-for="u in items"
							:key="u.name"
							type="button"
							class="panel student"
							@click="openStudent(u)"
						>
							<span class="identity">
								<StudentAvatar :name="u.first_name" :stars="u.stars" />
								<span class="name" :title="u.first_name">{{
									u.first_name
								}}</span>
							</span>
							<span class="rating">
								<span>{{
									u.test_count
										? 'Верно ' + u.correct + ' из ' + u.checked
										: 'Нет проверенных тестов'
								}}</span>
								<strong>{{
									u.rating == null
										? '—'
										: Number(u.rating).toLocaleString('ru-RU') + '%'
								}}</strong>
							</span>
							<span class="track" aria-hidden="true"
								><span :style="{ width: (u.rating ?? 0) + '%' }"
							/></span>
							<span v-if="u.summary" class="breakdown">
								<span><b>Стабильно</b> {{ strengths(u.summary, 2) }}</span>
								<span v-if="u.summary.error_count">
									<b>Ошибки</b> № {{ u.summary.focus[0].n }} ·
									{{ u.summary.focus[0].skill || u.summary.focus[0].title }}
									<template v-if="u.summary.error_count > 1">
										· ещё {{ u.summary.error_count - 1 }}</template
									>
								</span>
								<span v-else>Без ошибок</span>
							</span>
							<span v-else class="breakdown">Пока нет данных для разбора</span>
						</button>
					</div>
					<p v-else-if="!loading && !error">Ученики не найдены</p>
				</template>
				<template v-else-if="comparison">
					<small v-if="staff">{{ data.student?.first_name }}</small>
					<ScoreGrid
						v-if="items.length"
						:attempts="items"
						:more="more"
						:loading="loading"
						@detail="detail = $event"
						@more="load(true)"
						@recent="oldest = 0"
					/>
					<p v-else-if="!loading">Нет проверенных ответов</p>
				</template>
				<template v-else-if="data.student">
					<section v-if="summary" class="panel analysis">
						<div class="between">
							<h2>
								{{ summary.assisted ? 'Разбор ИИ' : 'По проверенным ответам' }}
							</h2>
							<button class="link" @click="compare">Сравнить тесты →</button>
						</div>
						<small>Тестов в разборе · {{ summary.attempts }} из 3</small>
						<p><b>Стабильно получается</b> · {{ strengths(summary) }}</p>
						<p v-if="!summary.error_count">
							Все задания выполнены на полный балл.
						</p>
						<template v-else>
							<p><b>Где были ошибки</b></p>
							<div
								v-for="(issue, i) in summary.focus.slice(
									0,
									expanded ? undefined : 3
								)"
								:key="i"
								class="issue"
							>
								<span>№ {{ issue.n }} · {{ issue.skill || issue.title }}</span>
								<small
									>{{ dateLabel(issue.date) }} ·
									<template v-if="issue.skill">{{ issue.title }} · </template
									>{{ issue.marks }} из {{ issue.maximum }} баллов</small
								>
							</div>
							<button
								v-if="summary.error_count > 3"
								class="link"
								:aria-expanded="expanded"
								@click="expanded = !expanded"
							>
								{{
									expanded ? 'Свернуть' : 'Все ошибки · ' + summary.error_count
								}}
							</button>
						</template>
					</section>
					<div class="dashboard">
						<section class="panel results">
							<div class="between">
								<h2>Результаты тестов</h2>
								<button v-if="items.length" class="link" @click="compare">
									Все работы ›
								</button>
							</div>
							<div
								class="row result"
								v-for="a in items.slice(0, 5)"
								:key="a.name"
							>
								<div>
									<b class="name">{{ a.title }}</b
									><small
										>{{ dateLabel(a.creation) }} · {{ checkedLabel(a) }}</small
									><CheckLabel :method="a.method" />
								</div>
								<div>
									<button :class="['grade', a.method]" @click="detail = a">
										{{ a.score }} / {{ a.maximum }} ›
									</button>
									<div v-if="a.maximum" class="bar mt-2">
										<div
											:style="{
												width:
													Math.min(
														100,
														Math.max(0, (a.score / a.maximum) * 100)
													) + '%',
											}"
										/>
									</div>
								</div>
							</div>
							<p v-if="!items.length">Пока нет проверенных ответов</p>
						</section>
						<section class="panel stack homework">
							<div class="between">
								<h2>Домашние задания</h2>
								<b class="accent text-xl">{{
									hw.issued ? percent(hw) + '%' : '—'
								}}</b>
							</div>
							<div class="bar">
								<div :style="{ width: percent(hw) + '%' }" />
							</div>
							<div class="between">
								<span
									>Принято {{ hw.accepted || 0 }} из {{ hw.issued || 0 }}</span
								><button v-if="hw.issued" class="link" @click="history()">
									Подробнее ›
								</button>
							</div>
							<div v-if="hw.issued" class="between meta">
								<span>Открыто {{ hw.opened }}</span
								><span>На проверке {{ hw.waiting }}</span
								><span>Не открыто {{ hw.issued - hw.opened }}</span>
							</div>
						</section>
					</div>
				</template>
				<Button
					v-if="more && (list || comparison)"
					:loading="loading"
					@click="load(true)"
					>Загрузить ещё</Button
				>
			</template>
		</main>
		<StudyImport
			v-if="staff && importing"
			:member="member"
			:initial-group="group"
			@close="importing = false"
			@imported="onImport"
		/>
		<StudyDialog v-if="detail" :title="detail.title" @close="closeDetail">
			<div class="stack">
				<small
					>{{ dateLabel(detail.creation) }} · {{ checkedLabel(detail) }}</small
				>
				<div class="muted between">
					<b>{{ detail.score }} / {{ detail.maximum }}</b
					><CheckLabel :method="detail.method" />
				</div>
				<router-link
					v-if="staff && detail.can_review"
					class="link"
					:to="{ name: 'QuizSubmission', params: { submission: detail.name } }"
					>Открыть проверку →</router-link
				>
				<div v-if="detail.cells.length" class="rows">
					<div v-for="c in detail.cells" :key="c.row" class="row">
						<div class="between">
							<b>{{ c.n ? `№ ${c.n}` : 'Без номера' }}</b><CheckLabel
								:method="c.method"
							/><span
								>{{ c.marks === null ? '—' : c.marks }} / {{ c.maximum }}</span
							>
						</div>
						<p v-if="c.note" class="whitespace-pre-wrap">{{ c.note }}</p>
						<button
							v-if="
								staff &&
								detail.can_review &&
								detail.method !== 'pending' &&
								correcting !== c
							"
							class="link"
							@click="editGrade(c)"
						>
							Исправить балл
						</button>
						<form
							class="stack"
							v-if="correcting === c"
							@submit.prevent="correct(c)"
						>
							<label
								>Баллы<input
									class="field"
									v-model.number="points"
									type="number"
									step="1"
									min="0"
									:max="c.maximum"
									required
							/></label>
							<label
								>Причина исправления для ученика<textarea
									class="field"
									v-model.trim="note"
									maxlength="500"
									required
								/>
							</label>
							<div class="between">
								<Button type="button" @click="correcting = null">Отмена</Button
								><Button
									type="submit"
									variant="solid"
									:loading="saving"
									:disabled="saving || !note || points === c.marks"
									>Сохранить</Button
								>
							</div>
						</form>
					</div>
				</div>
			</div>
		</StudyDialog>
		<StudyDialog
			v-if="historyRows"
			title="Домашние задания"
			@close="historyRows = null"
		>
			<div class="rows">
				<div class="row" v-for="r in historyRows" :key="r.name">
					<router-link
						v-if="!staff || admin || r.teacher === user.data.name"
						:to="{ name: 'HomeworkDetail', params: { assignmentID: r.name } }"
						class="name accent"
						>{{ r.title }}</router-link
					>
					<b v-else class="name">{{ r.title }}</b>
					<small
						>{{ r.needs_revision ? 'На доработке' : statuses[r.status] }} · до
						{{ dateLabel(r.due_at) }}</small
					>
				</div>
			</div>
			<Button
				v-if="historyRows.length < hw.issued"
				@click="history(historyRows.length)"
				>Загрузить ещё</Button
			>
		</StudyDialog>
	</div>
</template>
<script setup>
import {
	computed,
	inject,
	ref,
	watch,
	onUnmounted,
	defineAsyncComponent,
} from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { Button, call, toast } from 'frappe-ui'
import PageHeader from '@/components/Layouts/pages/PageHeader.vue'
import { resourceErrorMessage } from '@/utils/resource'
import StudyDialog from '@/components/Study/StudyDialog.vue'
import CheckLabel from '@/components/Study/CheckLabel.vue'
import StudentAvatar from '@/components/Study/StudentAvatar.vue'
import ScoreGrid from '@/components/Study/ScoreGrid.vue'
import '@/components/Study/study.css'
const StudyImport = defineAsyncComponent(() =>
	import('@/components/Study/StudyImport.vue')
)
const importing = ref(false)
const checkedLabel = (a) =>
	a.cells.length ? `${a.checked} из ${a.cells.length} проверено` : 'Только итог'
function onImport(count) {
	importing.value = false
	toast.success('Импортировано работ · ' + count)
	load()
}
const Statistics = defineAsyncComponent(() => import('./Statistics.vue'))
const route = useRoute(),
	router = useRouter(),
	user = inject('$user')
const admin = computed(() => !!user.data?.is_system_manager)
const staff = computed(
	() =>
		!!(
			admin.value ||
			user.data?.is_moderator ||
			user.data?.is_instructor ||
			user.data?.is_evaluator
		)
)
const member = computed(() =>
	staff.value ? String(route.query.student || '') : ''
)
const list = computed(() => staff.value && !member.value)
const comparison = computed(() => !list.value && route.query.compare === '1')
const group = ref(String(route.query.group || '')),
	search = ref(''),
	oldest = ref(0)
const data = ref({}),
	items = ref([]),
	loading = ref(false),
	error = ref(''),
	more = ref(false),
	detail = ref(null),
	historyRows = ref(null)
const inactive = ref(false)
const expanded = ref(false)
const strengths = (analysis, limit) =>
	analysis.strengths.slice(0, limit).join(', ') || 'Пока мало данных'
const summary = computed(() => data.value.summary)
const hw = computed(() => data.value.homework || {})
const percent = (h) =>
	h?.issued ? Math.round((h.accepted * 100) / h.issued) : 0
const dateLabel = (d) =>
	d ? d.slice(0, 10).split('-').reverse().join('.') : '—'
const statuses = {
	'To Do': 'К выполнению',
	'In Progress': 'В процессе',
	Review: 'На проверке',
	Done: 'Принято',
}
const crumbs = computed(() => {
	const links = [
		{
			label: staff.value ? 'Статистика учеников' : 'Моя статистика',
			route: { name: 'Statistics' },
		},
	]
	if (member.value)
		links.push({
			label: data.value.student?.first_name || 'Ученик',
			route: { name: 'Statistics', query: { student: member.value } },
		})
	if (comparison.value) links.push({ label: 'Сравнение тестов' })
	return links
})
function compare() {
	router.push({
		name: 'Statistics',
		query: {
			student: member.value || undefined,
			group: group.value || undefined,
			compare: '1',
		},
	})
}
function openStudent(u) {
	router.push({
		name: 'Statistics',
		query: {
			student: u.name,
			group: group.value || undefined,
		},
	})
}
const correcting = ref(null),
	points = ref(0),
	note = ref(''),
	saving = ref(false)
function closeDetail() {
	detail.value = null
	correcting.value = null
}
function editGrade(c) {
	correcting.value = c
	points.value = c.marks
	note.value = ''
}
async function correct(c) {
	if (saving.value) return
	const target = detail.value
	saving.value = true
	try {
		await call(
			'lms.lms.doctype.lms_quiz_submission.lms_quiz_submission.correct_grade',
			{
				submission: target.name,
				row_name: c.row,
				points: points.value,
				previous: c.marks,
				note: note.value,
			}
		)
		if (detail.value === target) {
			target.score += points.value - c.marks
			target.method = 'teacher'
			Object.assign(c, {
				marks: points.value,
				method: 'teacher',
				note: note.value,
			})
			correcting.value = null
			await load()
		}
		toast.success('Балл исправлен')
	} catch (e) {
		toast.error(resourceErrorMessage(e))
	} finally {
		saving.value = false
	}
}
let seq = 0,
	timer
async function load(append = false, silent = false) {
	if (!user.data || (append && loading.value)) return
	const token = ++seq
	loading.value = true
	error.value = ''
	if (!append && !silent) {
		expanded.value = false
		items.value = []
		more.value = false
	}
	const args = { group: group.value, offset: append ? items.value.length : 0 }
	try {
		const result = list.value
			? await call('lms.lms.study_progress.roster', {
					...args,
					search: search.value,
					inactive: Number(inactive.value),
				})
			: await call('lms.lms.study_progress.progress', {
					...args,
					member: member.value,
					oldest: oldest.value,
				})
		if (token !== seq) return
		if (!append) data.value = result
		const rows = result.students || result.attempts || []
		items.value = append ? [...items.value, ...rows] : rows
		more.value = result.more
		if (!append && route.query.attempt && !list.value) {
			detail.value = rows.find((a) => a.name === route.query.attempt)
			router.replace({ query: { ...route.query, attempt: undefined } })
		}
	} catch (e) {
		if (token === seq) {
			error.value = resourceErrorMessage(e)
			if (!append && !silent) data.value = {}
		}
	} finally {
		if (token === seq) loading.value = false
	}
}
watch(
	[member, comparison, () => user.data?.name],
	() => {
		clearTimeout(timer)
		seq++
		importing.value = false
		detail.value = null
		historyRows.value = null
		data.value = {}
		items.value = []
		search.value = ''
		group.value = String(route.query.group || '')
		oldest.value = 0
		load()
	},
	{ immediate: true }
)
watch([group, oldest, inactive], () => {
	detail.value = null
	load()
})
watch(search, () => {
	clearTimeout(timer)
	if (list.value) timer = setTimeout(() => load(), 250)
})
const socket = inject('$socket', null)
let refreshTimer,
	refreshPending = false
function refreshProgress() {
	clearTimeout(refreshTimer)
	refreshTimer = setTimeout(() => {
		if (!user.data || comparison.value) return
		if (loading.value || detail.value) {
			refreshPending = true
			return
		}
		refreshPending = false
		load(false, true)
	}, 600)
}
watch([loading, detail], () => {
	if (refreshPending && !loading.value && !detail.value) refreshProgress()
})
socket?.on('study_progress_changed', refreshProgress)
socket?.on('connect', refreshProgress)
onUnmounted(() => {
	socket?.off('study_progress_changed', refreshProgress)
	socket?.off('connect', refreshProgress)
	clearTimeout(refreshTimer)
	seq++
	clearTimeout(timer)
})
async function history(offset = 0) {
	const token = seq
	try {
		const rows = await call('lms.lms.study_progress.homework_history', {
			member: member.value,
			offset,
		})
		if (token === seq)
			historyRows.value = [...(offset ? historyRows.value : []), ...rows]
	} catch (e) {
		toast.error(resourceErrorMessage(e))
	}
}
</script>
<style scoped>
.roster-header > div:first-child {
	margin-right: auto;
}
.roster-header .field[type='search'] {
	flex: 1 1 180px;
	max-width: 430px;
}
.import-trigger {
	flex: none;
	min-height: 40px;
}
.roster-header small {
	margin-top: 4px;
}
.activity-tabs {
	display: flex;
	gap: 20px;
	border-bottom: 1px solid var(--outline-gray-2);
}
.activity-tabs button {
	padding: 10px 0;
	border-bottom: 2px solid transparent;
	color: var(--ink-gray-6);
	font-weight: 550;
}
.activity-tabs button[aria-pressed='true'] {
	border-color: currentColor;
	color: var(--ink-teal-7);
}
.breakdown {
	display: grid;
	gap: 5px;
	width: 100%;
	min-height: 44px;
}
.breakdown > span {
	display: -webkit-box;
	-webkit-box-orient: vertical;
	-webkit-line-clamp: 2;
	overflow: hidden;
}
.issue {
	margin-top: 8px;
}
.breakdown b {
	margin-right: 4px;
	color: var(--ink-gray-9);
	font-weight: 550;
}
.roster {
	display: grid;
	grid-template-columns: repeat(auto-fill, minmax(min(100%, 300px), 1fr));
	gap: 14px;
}
.student {
	display: flex;
	flex-direction: column;
	text-align: left;
	font-variant-numeric: tabular-nums;
}
.student:hover,
.student:focus-visible {
	border-color: var(--ink-teal-5);
	background: var(--surface-teal-1);
}
.identity,
.rating {
	display: flex;
	align-items: center;
	gap: 10px;
	width: 100%;
}
.identity {
	margin-bottom: 14px;
}
.identity .name {
	min-width: 0;
	overflow: hidden;
	white-space: nowrap;
	text-overflow: ellipsis;
	color: var(--ink-teal-7);
}
.breakdown,
.rating {
	color: var(--ink-gray-6);
	font-size: 13px;
}
.rating {
	justify-content: space-between;
}
.rating strong {
	color: var(--ink-gray-9);
	font-size: 20px;
	font-weight: 600;
}
.track {
	width: 100%;
	height: 7px;
	background: var(--surface-gray-3);
	border-radius: 6px;
	margin: 6px 0 12px;
}
.track > span {
	display: block;
	height: 100%;
	background: var(--ink-teal-5);
	border-radius: inherit;
}
.analysis {
	background: var(--surface-teal-1);
	border: none;
}
.analysis p {
	margin-top: 10px;
}
.analysis h2 {
	color: var(--ink-teal-7);
}
.dashboard {
	display: grid;
	grid-template-columns: minmax(0, 1.8fr) minmax(300px, 1fr);
	align-items: start;
	gap: 16px;
}
.result {
	display: grid;
	grid-template-columns: minmax(0, 1fr) max-content;
	gap: 12px;
	align-items: center;
	padding-inline: 0;
}
.name + small,
.badge {
	margin-top: 5px;
}
.filters select {
	max-width: min(100%, 290px);
}
@media (max-width: 900px) {
	.dashboard {
		display: flex;
		flex-direction: column;
	}
	.dashboard section {
		width: 100%;
	}
	.homework {
		order: -1;
	}
	.roster-header .field[type='search'] {
		flex-basis: 100%;
		max-width: none;
	}
	.filters {
		display: flex;
		flex-wrap: nowrap;
		width: 100%;
	}
	.filters select {
		flex: 1;
		max-width: none;
		min-width: 0;
		font-size: 13px;
		padding: 8px 4px;
	}
	.result .name {
		font-size: 14px;
	}
}
</style>
