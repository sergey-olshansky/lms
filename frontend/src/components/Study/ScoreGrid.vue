<template>
	<div class="stack">
		<div class="between controls">
			<div class="inline-row">
				<button
					class="tool"
					aria-label="Левее"
					:disabled="!index"
					@click="slide(-1)"
				>
					<span class="lucide-chevron-left size-4" />
				</button>
				<span
					>{{ index + 1
					}}{{
						shown > 1 ? '–' + Math.min(index + shown, attempts.length) : ''
					}}
					из {{ attempts.length }}{{ more ? '+' : '' }}</span
				>
				<button
					class="tool"
					aria-label="Правее"
					:disabled="loading || (!more && index + shown >= attempts.length)"
					@click="slide(1)"
				>
					<span class="lucide-chevron-right size-4" />
				</button>
			</div>
			<button class="link" @click="recent">
				К свежим
			</button>
			<select
				v-if="last"
				aria-label="Перейти к заданию"
				class="field"
				@change="jump($event)"
			>
				<option value="">К заданию</option>
				<option v-for="n in last" :key="n" :value="n">№ {{ n }}</option>
			</select>
		</div>
		<div
			ref="view"
			class="scroll-table"
			tabindex="0"
			role="region"
			aria-label="Баллы по заданиям"
			@scroll.passive="scroll"
		>
			<table
				:style="{
					'--col': width + 'px',
					'--pin': pin + 'px',
					width: pin + width * attempts.length + 'px',
				}"
			>
				<thead>
					<tr>
						<th scope="col">
							Задания<small v-if="last">до № {{ last }}</small>
						</th>
						<th v-for="a in attempts" :key="a.name" scope="col">
							<div class="between">
								<b class="accent">{{ day(a.creation) }}</b>
								<button
									class="grade"
									:class="a.method"
									@click="$emit('detail', a)"
								>
									{{ a.score }} / {{ a.maximum }} ›
								</button>
							</div>
							<span class="name">{{ a.title }}</span
							><small
								>{{ a.cells.length ? `${a.checked} из ${a.cells.length} проверено` : 'Только итог' }}
								<template v-if="a.method !== 'imported'"> · {{ a.creation.slice(11, 16) }}</template></small
							>
						</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<th scope="row">Проверка</th>
						<td v-for="a in attempts" :key="a.name">
							<CheckLabel :method="a.method" />
						</td>
					</tr>
					<tr v-for="n in last" :key="n" :data-position="n">
						<th scope="row">
							<button
								class="link"
								:aria-label="'Сравнить задание № ' + n"
								@click="task = n"
							>
								№ {{ n }} ›
							</button>
						</th>
						<td
							v-for="(set, i) in columns"
							:key="attempts[i].name"
							:class="{ absent: !set[n] }"
						>
							<span v-if="set[n]" class="mark" :class="color(set[n])">{{
								mark(set[n])
							}}</span>
						</td>
					</tr>
				</tbody>
			</table>
		</div>
		<div class="meta">
			Пусто — задания не было · Часы — ответ ещё не проверен
		</div>
		<StudyDialog v-if="task" :title="'Задание № ' + task" @close="task = null">
			<p class="meta">
				Есть в {{ matches.length }} из {{ attempts.length }} загруженных работ
			</p>
			<div v-for="a in matches" :key="a.name" class="row task">
				<div>
					<small>{{ day(a.creation) }}</small
					><b class="name">{{ a.title }}</b
					><CheckLabel :method="a.cell.method" />
				</div>
				<span class="mark" :class="color(a.cell)">{{ mark(a.cell) }}</span>
			</div>
			<Button v-if="more" :loading="loading" @click="$emit('more')"
				>Загрузить ещё</Button
			>
		</StudyDialog>
	</div>
</template>
<script setup>
import { ref, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { Button } from 'frappe-ui'
import CheckLabel from './CheckLabel.vue'
import StudyDialog from './StudyDialog.vue'
const props = defineProps({ attempts: Array, more: Boolean, loading: Boolean })
const emit = defineEmits(['more', 'detail', 'recent'])
const index = ref(0),
	shown = ref(1),
	pin = ref(90),
	width = ref(245),
	view = ref(),
	task = ref(null)
const day = (d) =>
	new Date(d.slice(0, 10) + 'T00:00:00')
		.toLocaleDateString('ru-RU', {
			day: 'numeric',
			month: 'short',
			year: 'numeric',
		})
		.replace(' г.', '')
const columns = computed(() =>
	props.attempts.map((a) => Object.fromEntries(a.cells.filter((c) => c.n != null).map((c) => [c.n, c])))
)
const last = computed(() =>
	props.attempts.reduce(
		(max, a) => a.cells.reduce((m, r) => Math.max(m, r.n ?? 0), max),
		0
	)
)
const matches = computed(() =>
	props.attempts.flatMap((a, i) =>
		columns.value[i][task.value]
			? [{ ...a, cell: columns.value[i][task.value] }]
			: []
	)
)
const mark = (c) => (c.marks === null ? '◷' : c.marks + ' / ' + c.maximum)
const color = (c) =>
	c.marks === null
		? 'pending'
		: c.marks >= c.maximum
		? 'correct'
		: c.marks > 0
		? 'partial'
		: 'wrong'
let watcher, timer
function resize() {
	if (!view.value) return
	const size = view.value.clientWidth
	pin.value = size < 360 ? 72 : 94
	shown.value = Math.max(
		1,
		Math.min(props.attempts.length, Math.floor((size - pin.value) / 220))
	)
	width.value = Math.max(1, (size - pin.value) / shown.value)
	nextTick(() => {
		if (view.value) view.value.scrollLeft = index.value * width.value
	})
}
function recent() {
	emit('recent')
	reset()
}
function reset() {
	index.value = 0
	if (view.value) {
		view.value.scrollLeft = 0
		view.value.scrollTop = 0
	}
}
function scroll() {
	const el = view.value
	if (!el) return
	index.value = Math.max(0, Math.round(el.scrollLeft / width.value))
	if (
		props.more &&
		!props.loading &&
		index.value + shown.value >= props.attempts.length - 2
	)
		emit('more')
	clearTimeout(timer)
	if (shown.value === 1)
		timer = setTimeout(() => {
			if (view.value && Math.abs(el.scrollLeft - index.value * width.value) > 1)
				el.scrollLeft = index.value * width.value
		}, 200)
}
function slide(dir) {
	if (
		dir > 0 &&
		index.value + shown.value >= props.attempts.length &&
		props.more
	) {
		emit('more')
		return
	}
	view.value.scrollLeft = (index.value + dir * shown.value) * width.value
}
function jump(e) {
	const row = view.value.querySelector(
		'[data-position="' + Number(e.target.value) + '"]'
	)
	view.value.scrollTop = row
		? row.offsetTop - view.value.querySelector('thead').offsetHeight
		: 0
	e.target.value = ''
}
watch(
	() => props.attempts[0]?.name,
	() => {
		reset()
		resize()
	},
	{ flush: 'post' }
)
onMounted(() => {
	resize()
	watcher = new ResizeObserver(resize)
	watcher.observe(view.value)
})
onUnmounted(() => {
	watcher?.disconnect()
	clearTimeout(timer)
})
</script>
<style scoped>
.scroll-table {
	position: relative;
	isolation: isolate;
	border: 1px solid var(--outline-gray-2);
	border-radius: 12px;
	overflow: auto;
	overscroll-behavior-x: contain;
	height: calc(100dvh - 260px);
	min-height: 320px;
	max-width: 100%;
}
table {
	table-layout: fixed;
	border-collapse: separate;
	border-spacing: 0;
	font-variant-numeric: tabular-nums;
	max-width: none;
}
td,
th {
	width: var(--col);
	padding: 7px;
	text-align: center;
	border-inline-end: 1px solid var(--outline-gray-2);
	border-bottom: 1px solid var(--outline-gray-2);
}
th {
	font-size: 13px;
	font-weight: 550;
	background: var(--surface-gray-1);
	position: sticky;
}
th:first-child {
	width: var(--pin);
	inset-inline-start: 0;
	z-index: 2;
	padding: 2px;
}
thead th {
	top: 0;
	z-index: 3;
	vertical-align: top;
	padding: 10px;
	text-align: start;
}
thead th:first-child {
	z-index: 4;
	vertical-align: middle;
	text-align: center;
}
thead .name {
	font-size: 14px;
	margin-block: 6px;
	max-height: min(8em, 19dvh);
	overflow-y: auto;
}
thead .between {
	gap: 4px;
}
thead .grade {
	font-size: 13px;
	min-height: 38px;
}
.mark {
	display: inline-flex;
	justify-content: center;
	min-width: 58px;
	padding: 4px 8px;
	white-space: nowrap;
	font-weight: 600;
	border-radius: 6px;
}
.correct {
	background: var(--surface-green-1);
}
.wrong {
	background: var(--surface-red-1);
	color: var(--ink-red-7);
}
.absent {
	background: var(--surface-gray-1);
}
.task {
	display: grid;
	grid-template-columns: minmax(0, 1fr) max-content;
	gap: 12px;
	align-items: center;
	padding-inline: 0;
}
.controls .tool {
	border: 1px solid var(--outline-gray-2);
}
@media (max-width: 740px) {
	.scroll-table {
		height: calc(100dvh - 285px);
	}
	.controls,
	.controls .inline-row {
		gap: 4px;
		font-size: 13px;
	}
	.controls .field {
		font-size: 13px;
		padding: 4px;
		width: 103px;
	}
	.controls .tool {
		min-width: 36px;
	}
	.controls .link {
		font-size: 12px;
	}
	th:first-child {
		font-size: 12px;
	}
}
</style>
