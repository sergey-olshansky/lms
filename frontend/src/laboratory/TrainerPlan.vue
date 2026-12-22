<template>
	<div class="planner">
		<div class="between">
			<button
				class="link"
				:aria-pressed="!!review"
				:disabled="!chosen.length && !review"
				@click="review = review ? null : chosen"
			>
				{{ review ? 'Показать все темы' : 'Выбранные темы · ' + chosen.length }}
			</button>
			<button class="link" :disabled="busy || !chosen.length" @click="reset">
				Обнулить
			</button>
		</div>
		<div class="plan">
			<div class="plan-row meta">
				<span>№</span><span>Тема</span><span>Есть</span><span>Взять</span>
			</div>
			<label
				v-for="n in review || numbers"
				:key="n"
				class="plan-row"
				:class="{ active: targets[n] > 0 }"
			>
				<b>{{ n }}</b>
				<span>{{ topics[n] }}</span>
				<span>{{ counts[n].total }}</span>
				<input
					class="field"
					type="number"
					inputmode="numeric"
					min="0"
					step="1"
					:max="limit(n)"
					:aria-label="'Количество заданий № ' + n"
					:aria-invalid="invalid(n)"
					v-model.number="targets[n]"
					:disabled="busy || (!limit(n) && !amount(n))"
					placeholder="0"
				/>
			</label>
		</div>
		<p v-if="bad" role="alert" class="warn">
			Для № {{ bad }} укажите целое число от 0 до {{ limit(bad) }}.
		</p>
		<p v-if="existing" class="meta">
			Уже в составе · {{ existing }}. «Дополнить» сохранит эти задания, «Собрать
			заново» заменит их.
		</p>
		<div class="between">
			<strong role="status">Всего вопросов · {{ total }}</strong>
			<div class="inline-row">
				<button
					v-if="existing"
					:disabled="busy || !canReplace"
					@click="submit(false)"
				>
					Собрать заново
				</button>
				<button
					class="primary"
					:disabled="busy || !canFill"
					@click="submit(true)"
				>
					{{ existing ? 'Дополнить' : 'Собрать тренажёр' }}
				</button>
			</div>
		</div>
	</div>
</template>
<script setup>
import { computed, ref } from 'vue'
const props = defineProps({
	numbers: Array,
	topics: Object,
	counts: Object,
	selection: Object,
	sources: Array,
	busy: Boolean,
})
const emit = defineEmits(['synthesize'])
const selected = (n) => props.selection[n] || []
const targets = ref(
	Object.fromEntries(
		props.numbers
			.filter((n) => selected(n).length)
			.map((n) => [n, selected(n).length]),
	),
)
const existing = computed(() =>
	props.numbers.reduce((sum, n) => sum + selected(n).length, 0),
)
const amount = (n) => targets.value[n] || 0
// Keep the same rows while someone clears a field to type a new value.
const review = ref(null)
const chosen = computed(() => props.numbers.filter((n) => amount(n) !== 0))
const total = computed(() =>
	props.numbers.reduce((sum, n) => sum + amount(n), 0),
)
const limit = (n) =>
	props.counts[n].total +
	selected(n).filter((row) => !props.sources.includes(row.source)).length
const invalid = (n) =>
	!Number.isInteger(amount(n)) || amount(n) < 0 || amount(n) > limit(n)
const bad = computed(() => props.numbers.find(invalid))
const canFill = computed(
	() =>
		!bad.value &&
		total.value > existing.value &&
		props.numbers.every((n) => amount(n) >= selected(n).length),
)
const canReplace = computed(
	() =>
		!bad.value &&
		total.value > 0 &&
		props.numbers.every((n) => amount(n) <= props.counts[n].total),
)
function reset() {
	targets.value = {}
	review.value = null
}
function submit(keep) {
	emit(
		'synthesize',
		keep,
		props.numbers
			.filter((n) => amount(n) > 0)
			.map((slot) => ({ slot, count: amount(slot) })),
	)
}
</script>
<style scoped>
.planner {
	display: flex;
	flex-direction: column;
	gap: 10px;
	min-height: 0;
}
.planner .link[aria-pressed='true'] {
	text-decoration: underline;
}
.planner .between {
	flex: none;
}
.inline-row button {
	padding: 9px 12px;
	border: 1px solid var(--outline-gray-2);
	border-radius: 10px;
	font-weight: 550;
}
.inline-row .primary {
	background: var(--ink-teal-7);
	color: var(--surface-base);
}
.plan {
	min-height: 148px;
	overflow-y: auto;
	overscroll-behavior: contain;
	border: 1px solid var(--outline-gray-2);
	border-radius: 10px;
	scroll-padding-top: 42px;
}
.plan-row {
	display: grid;
	grid-template-columns: 26px minmax(0, 1fr) 44px 68px;
	align-items: center;
	gap: 8px;
	padding: 6px 12px;
	font-variant-numeric: tabular-nums;
}
.plan-row + .plan-row {
	border-top: 1px solid var(--outline-gray-2);
}
.plan-row.meta {
	display: grid;
	position: sticky;
	top: 0;
	background: var(--surface-gray-2);
	padding-block: 9px;
}
.plan-row.active {
	background: var(--surface-teal-1);
}
.plan-row > :nth-child(n + 3) {
	text-align: center;
}
.study .plan-row input.field {
	margin: 0;
	padding: 6px 2px;
	text-align: center;
	appearance: textfield;
	width: 100%;
}
.plan-row input::-webkit-inner-spin-button {
	appearance: none;
}
.study .plan-row input.field[aria-invalid='true'] {
	border-color: var(--ink-red-6);
}
@media (max-width: 500px) {
	.planner {
		gap: 6px;
	}
	.planner .inline-row button {
		font-size: 14px;
	}
	.planner strong {
		font-size: 14px;
	}
	.plan-row {
		grid-template-columns: 20px minmax(0, 1fr) 32px 48px;
		gap: 5px;
		padding-inline: 6px;
		font-size: 13px;
	}
}
@media (max-height: 680px) {
	.planner .inline-row button {
		padding: 8px;
		font-size: 13px;
	}
	.plan {
		min-height: 110px;
	}
	.planner .meta {
		font-size: 12px;
	}
}
</style>
