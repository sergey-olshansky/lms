<template>
	<div
		class="flex h-full min-w-0 flex-col overflow-y-auto"
		ref="page"
		@scroll.passive="reveal"
	>
		<PageHeader :breadcrumbs="crumbs">
			<template #actions>
				<Button
					v-if="user.data?.is_instructor && !readonly"
					variant="outline"
					@click="router.push({ name: 'Laboratory' })"
				>
					<span class="lucide-flask-conical mr-1 size-4" />Лаборатория
				</Button>
				<Button
					variant="outline"
					@click="router.push({ name: 'QuizManagement' })"
					>Управление</Button
				>
				<Button
					v-if="!readonly"
					variant="solid"
					@click="router.push({ name: 'NewQuiz' })"
					>Новый тест</Button
				>
			</template>
		</PageHeader>
		<div class="study workspace stack">
			<div class="between">
				<div>
					<h1>
						{{ group?.title || (favorites ? 'Избранное' : 'Группы тестов') }}
					</h1>
					<small>{{ count }} {{ word(count) }}</small>
				</div>
				<Button
					v-if="!readonly && group?.editable"
					variant="outline"
					@click="editGroup(group)"
					>Настроить</Button
				>
				<Button
					v-else-if="!readonly && !group && !favorites"
					variant="solid"
					@click="editGroup()"
					>＋ Создать группу</Button
				>
			</div>
			<div class="between">
				<input
					class="field"
					type="search"
					v-model="search"
					:placeholder="
						group ? 'Поиск в группе' : 'Поиск по тестам, курсам и номерам'
					"
					aria-label="Поиск тестов"
				/>
				<div v-if="!group && !favorites" class="inline-row">
					<Button @click="openGroup('favorites')">☆ Избранное</Button>
					<Button @click="router.push({ name: 'HomeworkExecution' })"
						>Назначенные</Button
					>
					<Button
						@click="
							router.push({
								name: 'QuizSubmissions',
								query: { review_status: 'pending_review' },
							})
						"
						>На проверку</Button
					>
				</div>
				<button
					v-if="showList && visible.length && !readonly"
					type="button"
					class="link"
					@click="selected = visible.map((r) => r.name)"
				>
					Выбрать все
				</button>
			</div>
			<p role="alert" v-if="error && !mode" class="error">{{ error }}</p>
			<p v-if="loading">Загрузка…</p>
			<div v-else-if="!showList" class="folders">
				<button
					v-for="g in groups"
					:key="g.name"
					class="panel folder"
					type="button"
					@click="openGroup(g.name)"
				>
					<span class="folderIcon" :class="{ warn: review(g) }"
						><span
							:class="
								review(g) ? 'lucide-triangle-alert' : 'lucide-folder-open'
							"
							class="size-5"
					/></span>
					<span class="grow text-start"
						><b>{{ g.title }}</b
						><small>{{
							review(g)
								? 'Уточнить перед назначением'
								: g.full_variant
								? 'Полные варианты экзамена'
								: 'Тесты группы'
						}}</small></span
					>
					<b>{{ g.count }}</b
					><span class="lucide-chevron-right size-4" />
				</button>
				<p v-if="!groups.length">Пока нет групп. Создайте тест или группу.</p>
			</div>
			<template v-else>
				<p v-if="search" class="meta">Найдено · {{ visible.length }}</p>
				<div class="rows" v-if="visible.length">
					<div
						v-for="q in visible.slice(0, shown)"
						:key="q.name"
						class="row quiz-row"
						:class="{ picked: selected.includes(q.name) }"
					>
						<Checkbox
							v-if="!readonly"
							:model-value="selected.includes(q.name)"
							@update:model-value="toggle(selected, q.name, $event)"
							:aria-label="'Выбрать ' + q.title"
						/>
						<div class="desc">
							<small v-if="!group" class="accent">{{
								q.groups.map((id) => map.get(id)?.title).join(' · ')
							}}</small>
							<router-link
								:to="{ name: 'QuizForm', params: { quizID: q.name } }"
								class="name"
								>{{ q.title }}</router-link
							>
							<small
								>{{ q.size }} {{ word(q.size, true) }} ·
								{{ q.course_title || 'Без курса' }}</small
							>
							<small v-if="duplicates.has(q.title)" class="accent">{{
								version(q)
							}}</small>
							<small class="warn" v-if="unresolved(q)"
								>Проверьте группу и номер задания</small
							>
						</div>
						<div class="actions">
							<button
								class="tool"
								aria-label="В избранное"
								:aria-pressed="stars.includes(q.name)"
								@click="toggleStar(q.name)"
							>
								<span
									class="lucide-star size-5"
									:class="{ accent: stars.includes(q.name) }"
								/>
							</button>
							<template v-if="!readonly">
								<button
									class="tool"
									aria-label="Изменить группы"
									title="Изменить группы"
									@click="move([q.name])"
								>
									<span class="lucide-folder-input size-5" />
								</button>
								<Button v-if="unresolved(q)" @click="move([q.name])"
									>Уточнить</Button
								>
								<Button
									v-else
									variant="solid"
									:disabled="!q.size"
									@click="issue(q)"
									>Назначить</Button
								>
							</template>
						</div>
					</div>
				</div>
				<p v-else>
					{{
						search
							? 'Ничего не найдено'
							: favorites
							? 'Добавьте тест в избранное, нажав на звезду.'
							: 'В группе пока нет тестов. Добавьте их из другой группы.'
					}}
				</p>
				<div v-if="selected.length" class="panel between selection">
					<b>Выбрано · {{ selected.length }}</b>
					<button class="link" @click="selected = []">Сбросить</button>
					<Button variant="solid" @click="move(selected)">Группы</Button>
				</div>
			</template>
		</div>
		<StudyDialog v-if="mode" :title="heading" @close="close">
			<form class="stack" @submit.prevent="submit">
				<div v-if="current" class="muted">
					<b class="name">{{ current.title }}</b>
					<small
						>{{ current.course_title || 'Без курса' }} · {{ current.size }}
						{{ word(current.size, true) }}</small
					>
					<small v-if="current.lesson_title"
						>Урок · {{ current.lesson_title }}</small
					>
					<small v-if="duplicates.has(current.title)">{{
						version(current)
					}}</small>
				</div>
				<template v-if="mode === 'issue'">
					<HomeworkStudentPicker v-model="recipient" />
					<label
						>Срок сдачи<input
							type="date"
							required
							class="field"
							v-model="due"
							:min="datePlus(1)"
					/></label>
					<label
						>Комментарий ученику<textarea
							class="field"
							rows="2"
							maxlength="500"
							v-model="note"
						/>
					</label>
					<Checkbox
						v-model="requireSolution"
						label="Запросить отдельный файл к домашней работе"
					/>
				</template>
				<template v-else-if="mode === 'move'">
					<Checkbox
						v-for="g in groups.filter((g) => !review(g))"
						:key="g.name"
						:model-value="targets.includes(g.name)"
						@update:model-value="toggle(targets, g.name, $event)"
						:label="g.title"
					/>
					<label
						>Или создать группу<input
							class="field"
							v-model.trim="newTitle"
							maxlength="80"
					/></label>
					<label v-if="current"
						>Номер задания<input
							class="field"
							type="number"
							min="0"
							max="999"
							v-model.number="slot"
					/></label>
					<Checkbox v-else v-model="replace" label="Заменить прежние группы" />
				</template>
				<template v-else>
					<label
						>Название группы<input
							required
							class="field"
							v-model.trim="newTitle"
							maxlength="80"
					/></label>
					<Checkbox v-model="variant" label="Полные варианты экзамена" />
				</template>
				<p v-if="error" role="alert" class="error">{{ error }}</p>
				<Button
					type="submit"
					variant="solid"
					:loading="saving"
					:disabled="
						saving ||
						(mode === 'issue' && !recipient) ||
						(mode === 'move' && !targets.length && !newTitle)
					"
					>{{ mode === 'issue' ? 'Назначить' : 'Сохранить' }}</Button
				>
			</form>
		</StudyDialog>
	</div>
</template>

<script setup>
import { computed, inject, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button, Checkbox, call, toast } from 'frappe-ui'
import PageHeader from '@/components/Layouts/pages/PageHeader.vue'
import StudyDialog from '@/components/Study/StudyDialog.vue'
import HomeworkStudentPicker from '@/components/HomeworkStudentPicker.vue'
import { resourceErrorMessage } from '@/utils/resource'
import '@/components/Study/study.css'

const user = inject('$user'),
	readonly = !!window.read_only_mode,
	router = useRouter(),
	route = useRoute()
const page = ref(),
	data = ref({ quizzes: [], groups: [] }),
	loading = ref(true),
	saving = ref(false),
	error = ref('')
const shown = ref(80)
const search = ref(''),
	selected = ref([]),
	mode = ref(''),
	current = ref(),
	newTitle = ref(''),
	variant = ref(false)
const moveIds = ref([]),
	targets = ref([]),
	replace = ref(false),
	slot = ref(0)
const recipient = ref(''),
	due = ref(''),
	note = ref(''),
	requireSolution = ref(false),
	requestId = ref('')
const starKey = 'quiz-stars:' + user.data?.name
const stars = ref([])
try {
	const saved = JSON.parse(localStorage.getItem(starKey))
	if (Array.isArray(saved)) stars.value = saved
} catch {}
function toggle(ids, id, on) {
	if (on && !ids.includes(id)) ids.push(id)
	else if (!on && ids.includes(id)) ids.splice(ids.indexOf(id), 1)
}
function toggleStar(id) {
	stars.value = stars.value.includes(id)
		? stars.value.filter((v) => v !== id)
		: [...stars.value, id]
	try {
		localStorage.setItem(starKey, JSON.stringify(stars.value))
	} catch {}
}
const api = (fn, args = {}) => call('lms.lms.quiz_catalog.' + fn, args)
const review = (g) => ['review', 'conflict'].includes(g?.kind)
const rank = (g) =>
	[
		'drill',
		'variant',
		'half',
		'fragment',
		'other',
		'custom',
		'conflict',
		'review',
	].indexOf(g.kind)
const groups = computed(() =>
	[...data.value.groups].sort(
		(a, b) => rank(a) - rank(b) || a.title.localeCompare(b.title, 'ru')
	)
)
const map = computed(() => new Map(groups.value.map((g) => [g.name, g])))
const group = computed(() => map.value.get(route.query.group))
const favorites = computed(() => route.query.group === 'favorites')
const showList = computed(
	() => !!(group.value || favorites.value || search.value.trim())
)
const count = computed(
	() =>
		group.value?.count ??
		(favorites.value ? visible.value.length : data.value.quizzes.length)
)
const crumbs = computed(() => [
	{ label: __('Quizzes'), route: { name: 'Quizzes' } },
	...(group.value || favorites.value
		? [{ label: group.value?.title || 'Избранное' }]
		: []),
])
const heading = computed(
	() =>
		({
			issue: 'Назначить тест',
			move: 'Группы тестов',
			edit: 'Настроить группу',
			new: 'Создать группу',
		}[mode.value])
)
const unresolved = (q) =>
	!q.groups.length || q.groups.every((k) => review(map.value.get(k)))
const duplicates = computed(() => {
	const seen = new Set(),
		dupes = new Set()
	for (const q of data.value.quizzes) {
		if (seen.has(q.title)) dupes.add(q.title)
		seen.add(q.title)
	}
	return dupes
})
function word(n, tasks = false) {
	const forms = tasks
		? ['задание', 'задания', 'заданий']
		: ['тест', 'теста', 'тестов']
	return forms[
		n % 100 > 10 && n % 100 < 15
			? 2
			: n % 10 === 1
			? 0
			: n % 10 >= 2 && n % 10 <= 4
			? 1
			: 2
	]
}
const version = (q) =>
	'Изменён ' +
	String(q.modified).slice(0, 10).split('-').reverse().join('.') +
	' · ID ' +
	q.name
const clean = (v) =>
	v
		.toLowerCase()
		.replaceAll('ё', 'е')
		.replace(/часть(\d)/g, 'часть $1')
		.replace(/[^\p{L}\d]+/gu, ' ')
		.trim()
const visible = computed(() => {
	const terms = clean(search.value).split(' ').filter(Boolean)
	return data.value.quizzes
		.filter((q) => {
			if (
				(group.value && !q.groups.includes(group.value.name)) ||
				(favorites.value && !stars.value.includes(q.name))
			)
				return false
			const text = clean(
				[
					q.title,
					q.name,
					q.course_title,
					...q.groups.map((id) => map.value.get(id)?.title),
				].join(' ')
			)
			return terms.every((v, i) =>
				!/^\d+$/.test(v)
					? text.includes(v)
					: q.task_number &&
					  v.length <= 3 &&
					  !['часть', 'tasks'].includes(terms[i - 1])
					? q.task_number === Number(v)
					: text.split(' ').includes(v)
			)
		})
		.sort(
			(a, b) =>
				a.task_number - b.task_number ||
				Number(!a.lesson) - Number(!b.lesson) ||
				b.modified.localeCompare(a.modified) ||
				a.title.localeCompare(b.title, 'ru', { numeric: true })
		)
})
watch([() => route.query.group, search], () => {
	selected.value = []
	shown.value = 80
})
watch(
	() => route.query.group,
	() => {
		search.value = ''
		page.value?.scrollTo?.(0, 0)
	}
)
function reveal() {
	const el = page.value
	if (
		el &&
		shown.value < visible.value.length &&
		el.scrollTop + el.clientHeight >= el.scrollHeight - 550
	)
		shown.value += 80
}
function openGroup(group) {
	router.push({ name: 'Quizzes', query: { group } })
}
async function load() {
	error.value = ''
	try {
		data.value = await api('library')
	} catch (e) {
		error.value = resourceErrorMessage(e)
	} finally {
		loading.value = false
	}
}
onMounted(async () => {
	await load()
	const item = route.query.arrange
	if (item && !readonly && data.value.quizzes.some((q) => q.name === item)) {
		move([item])
		router.replace({ name: 'Quizzes' })
	}
})
function close() {
	if (!saving.value) {
		mode.value = ''
		error.value = ''
	}
}
function editGroup(g) {
	current.value = null
	newTitle.value = g?.title || ''
	variant.value = !!g?.full_variant
	mode.value = g ? 'edit' : 'new'
}
function move(ids) {
	moveIds.value = [...ids]
	current.value =
		ids.length === 1 ? data.value.quizzes.find((r) => r.name === ids[0]) : null
	targets.value =
		current.value?.groups.filter((id) => !review(map.value.get(id))) || []
	slot.value = current.value?.task_number || ''
	newTitle.value = ''
	replace.value = !!current.value
	mode.value = 'move'
}
function datePlus(n) {
	const d = new Date(data.value.today + 'T00:00:00Z')
	d.setUTCDate(d.getUTCDate() + n)
	return d.toISOString().slice(0, 10)
}
function issue(q) {
	current.value = q
	recipient.value = ''
	due.value = datePlus(3)
	note.value = ''
	requireSolution.value = false
	requestId.value = Array.from(
		crypto.getRandomValues(new Uint8Array(16)),
		(b) => b.toString(16).padStart(2, '0')
	).join('')
	mode.value = 'issue'
}
async function submit() {
	if (saving.value || readonly) return
	error.value = ''
	saving.value = true
	try {
		if (mode.value === 'issue') {
			const res = await api('assign', {
				quiz: current.value.name,
				student: recipient.value,
				due: due.value,
				request_id: requestId.value,
				note: note.value,
				require_solution: Number(requireSolution.value),
			})
			toast.success(res.already_active ? 'Тест уже назначен' : 'Тест назначен')
			await router.push({
				name: 'HomeworkDetail',
				params: { assignmentID: res.name },
			})
		} else {
			if (newTitle.value) {
				const id = await api('save_group', {
					title: newTitle.value,
					name: mode.value === 'edit' ? group.value.name : '',
					full_variant: Number(mode.value !== 'move' && variant.value),
				})
				if (mode.value === 'move') {
					targets.value.push(id)
					newTitle.value = ''
				}
			}
			if (mode.value === 'move')
				await api('regroup', {
					quizzes: moveIds.value,
					groups: targets.value,
					replace: Number(replace.value),
					task_number: current.value ? Number(slot.value) : null,
				})
			selected.value = []
			await load()
		}
		mode.value = ''
	} catch (e) {
		error.value = resourceErrorMessage(e)
	} finally {
		saving.value = false
	}
}
</script>
<style scoped>
.folders {
	display: grid;
	grid-template-columns: repeat(auto-fit, minmax(min(315px, 100%), 1fr));
	gap: 14px;
}
.folder,
.quiz-row,
.actions {
	display: flex;
	align-items: center;
	gap: 14px;
}
.folder:hover,
.picked {
	background: var(--surface-gray-1);
}
.folderIcon {
	display: grid;
	place-items: center;
	flex: none;
	width: 40px;
	height: 40px;
	border-radius: 12px;
	background: var(--surface-teal-1);
	color: var(--ink-teal-7);
}
.desc {
	flex: 1;
	min-width: 0;
}
.quiz-row input {
	width: 18px;
	height: 18px;
	flex: none;
}
.quiz-row small {
	margin-top: 4px;
}
.actions {
	gap: 7px;
}
.selection {
	position: sticky;
	bottom: 12px;
	background: var(--surface-base);
	box-shadow: 0 2px 12px var(--outline-gray-2);
}
@media (max-width: 740px) {
	.quiz-row {
		display: grid;
		grid-template-columns: 20px minmax(0, 1fr);
		align-items: start;
		gap: 8px;
	}
	.quiz-row input {
		margin-top: 2px;
	}
	.desc,
	.actions {
		grid-column: 2;
	}
	.actions .tool:first-child {
		margin-inline-end: auto;
	}
	.actions > :last-child {
		min-height: 42px;
	}
	.selection {
		bottom: 78px;
	}
	.folder {
		gap: 10px;
	}
}
</style>
