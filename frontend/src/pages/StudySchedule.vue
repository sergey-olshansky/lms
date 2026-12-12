<template>
	<div class="flex h-full min-w-0 flex-col overflow-y-auto">
		<PageHeader
			:breadcrumbs="[
				{
					label: __('Homework workspace'),
					route: { name: 'HomeworkExecution' },
				},
				{ label: 'Расписание' },
			]"
		/>
		<main class="study workspace stack">
			<h1>Расписание занятий</h1>
			<HomeworkStudentPicker v-if="staff" v-model="student" />
			<p role="alert" v-if="error" class="error">{{ error }}</p>
			<div v-if="student || !staff" class="calendar">
				<div class="panel stack">
					<div class="between">
						<button
							class="tool"
							aria-label="Предыдущий месяц"
							@click="turn(-1)"
						>
							‹
						</button>
						<h2>{{ monthTitle }}</h2>
						<button class="tool" aria-label="Следующий месяц" @click="turn(1)">
							›
						</button>
					</div>
					<div class="days">
						<small v-for="d in week" :key="d">{{ d }}</small>
						<span v-for="n in (month.getDay() + 6) % 7" :key="'empty' + n" />
						<button
							v-for="n in days"
							:key="n"
							:aria-pressed="chosen === key(n)"
							:class="{ lesson: onDate(n).length }"
							@click="pick(n)"
						>
							{{ n }}
						</button>
					</div>
					<section>
						<h3>{{ display(chosen) }}</h3>
						<div v-for="s in active" :key="s.name" class="row between">
							<div>
								<b>{{ clock(s.starts_at) }} · {{ s.title }}</b
								><small v-if="s.weekdays"
									>Еженедельно ·
									{{
										s.weekdays
											.split(',')
											.map((d) => week[Number(d)])
											.join(', ')
									}}</small
								>
							</div>
							<button
								class="link"
								v-if="staff && s.teacher === user.data.name"
								@click="edit(s)"
							>
								Изменить
							</button>
						</div>
						<small v-if="!active.length">На этот день занятий нет.</small>
					</section>
				</div>
				<form class="stack panel" v-if="staff" @submit.prevent="save(false)">
					<h2>{{ form.name ? 'Изменить занятие' : 'Назначить занятие' }}</h2>
					<label
						>Название<input
							v-model.trim="form.title"
							class="field"
							required
							maxlength="70"
					/></label>
					<label
						>Дата<input
							type="date"
							v-model="form.lesson_date"
							class="field"
							required
					/></label>
					<label
						>Время начала<input
							type="time"
							v-model="form.starts_at"
							class="field"
							required
					/></label>
					<fieldset>
						<legend>Повторять каждую неделю</legend>
						<div class="days">
							<button
								type="button"
								v-for="(d, i) in week"
								:key="d"
								:aria-pressed="form.weekdays.includes(i)"
								@click="
									form.weekdays = form.weekdays.includes(i)
										? form.weekdays.filter((n) => n !== i)
										: [...form.weekdays, i]
								"
							>
								{{ d }}
							</button>
						</div>
						<small>Для разового занятия оставьте дни пустыми.</small>
					</fieldset>
					<Button variant="solid" type="submit" :loading="saving"
						>Сохранить</Button
					>
					<Button v-if="form.name" type="button" @click="edit()"
						>Новое занятие</Button
					>
					<Button v-if="form.name" type="button" theme="red" @click="remove"
						>Удалить занятие и повторы</Button
					>
				</form>
			</div>
		</main>
	</div>
</template>
<script setup>
import { computed, inject, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Button, call, toast } from 'frappe-ui'
import { resourceErrorMessage } from '@/utils/resource'
import HomeworkStudentPicker from '@/components/HomeworkStudentPicker.vue'
import PageHeader from '@/components/Layouts/pages/PageHeader.vue'
import '@/components/Study/study.css'
const user = inject('$user'),
	route = useRoute()
const staff = computed(
	() =>
		!!(
			user.data?.is_system_manager ||
			user.data?.is_moderator ||
			user.data?.is_instructor ||
			user.data?.is_evaluator
		)
)
const student = ref(staff.value ? String(route.query.student || '') : '')
const week = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'],
	today = new Date()
const month = ref(new Date(today.getFullYear(), today.getMonth(), 1))
const pad = (n) => String(n).padStart(2, '0')
const key = (n) =>
	[month.value.getFullYear(), pad(month.value.getMonth() + 1), pad(n)].join('-')
const chosen = ref(key(today.getDate()))
const display = (d) =>
	new Date(d + 'T00:00:00').toLocaleDateString('ru-RU', {
		weekday: 'long',
		day: 'numeric',
		month: 'long',
	})
const clock = (t) => String(t).split(':').slice(0, 2).map(pad).join(':')
const monthTitle = computed(() =>
	month.value.toLocaleDateString('ru-RU', { month: 'long', year: 'numeric' })
)
const days = computed(() =>
	new Date(month.value.getFullYear(), month.value.getMonth() + 1, 0).getDate()
)
const rows = ref([]),
	form = ref({}),
	error = ref(''),
	saving = ref(false)
const onDate = (n) =>
	rows.value
		.filter(
			(s) =>
				s.lesson_date === key(n) ||
				(s.lesson_date < key(n) &&
					s.weekdays
						?.split(',')
						.includes(String((month.value.getDay() + n + 5) % 7)))
		)
		.sort((a, b) => clock(a.starts_at).localeCompare(clock(b.starts_at)))
const active = computed(() => onDate(Number(chosen.value.slice(-2))))
function pick(n) {
	chosen.value = key(n)
	edit()
}
function turn(d) {
	month.value = new Date(
		month.value.getFullYear(),
		month.value.getMonth() + d,
		1
	)
	pick(1)
}
function edit(s) {
	form.value = s
		? {
				name: s.name,
				title: s.title,
				lesson_date: s.lesson_date,
				starts_at: clock(s.starts_at),
				weekdays: s.weekdays ? s.weekdays.split(',').map(Number) : [],
		  }
		: {
				name: '',
				title: '',
				lesson_date: chosen.value,
				starts_at: '',
				weekdays: [],
		  }
}
let version = 0
async function load() {
	const seq = ++version
	rows.value = []
	error.value = ''
	edit()
	if (staff.value && !student.value) return
	try {
		const result = await call('lms.lms.study_progress.sessions', {
			member: student.value,
		})
		if (seq === version) rows.value = result
	} catch (e) {
		if (seq === version) error.value = resourceErrorMessage(e)
	}
}
watch(student, load, { immediate: true })
function remove() {
	if (window.confirm('Удалить занятие со всеми повторами?')) save(true)
}
async function save(del) {
	if (saving.value) return
	saving.value = true
	try {
		const item = form.value
		await call(
			'lms.lms.study_progress.' + (del ? 'remove_session' : 'save_session'),
			{ member: student.value, ...(del ? { name: item.name } : item) }
		)
		if (!del) {
			month.value = new Date(item.lesson_date.slice(0, 7) + '-01T00:00:00')
			chosen.value = item.lesson_date
		}
		await load()
		toast.success('Расписание обновлено')
	} catch (e) {
		error.value = resourceErrorMessage(e)
	} finally {
		saving.value = false
	}
}
</script>
<style scoped>
.calendar {
	display: grid;
	grid-template-columns: repeat(auto-fit, minmax(min(345px, 100%), 1fr));
	align-items: start;
	gap: 14px;
	max-width: 880px;
}
.days {
	display: grid;
	grid-template-columns: repeat(7, minmax(0, 1fr));
	gap: 4px;
	text-align: center;
}
.days button,
.days label {
	padding-block: 10px;
	border-radius: 8px;
}
.days .lesson {
	background: var(--surface-teal-2);
	color: var(--ink-teal-7);
	font-weight: 600;
}
.days button[aria-pressed='true'] {
	box-shadow: inset 0 0 0 2px var(--ink-teal-6);
}
.tool {
	font-size: 23px;
}
</style>
