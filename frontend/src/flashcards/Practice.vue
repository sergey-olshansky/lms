<template>
	<div class="flex h-full min-w-0 flex-col overflow-y-auto">
		<PageHeader :breadcrumbs="[back, { label: quiz?.title || 'Тренировка' }]" />
		<main class="study workspace stack practice">
			<div v-if="error" role="alert" class="error">
				{{ error }} <Button @click="load">Открыть заново</Button>
			</div>
			<p v-if="!quiz && !error">Загрузка…</p>
			<template v-if="quiz">
				<h1>{{ quiz.title }}</h1>
				<div v-if="homework" class="between">
					<router-link class="link" :to="back.route"
						>← Вернуться к ДЗ</router-link
					>
					<small>{{
						quiz.preview
							? 'Предпросмотр без записи результата'
							: 'В ДЗ сохраняется первое прохождение'
					}}</small>
				</div>
				<template v-if="current">
					<div>
						<div class="between">
							<span>Карточка {{ position + 1 }} из {{ order.length }}</span>
							<span class="accent">Верно · {{ correct }}</span>
						</div>
						<progress
							:value="position"
							:max="order.length"
							aria-label="Пройдено карточек"
						/>
					</div>
					<form class="panel stack" @submit.prevent="advance(false)">
						<div class="formula" id="front">{{ current.prompt }}</div>
						<fieldset
							v-if="current.options"
							class="stack min-w-0"
							:disabled="busy"
						>
							<legend class="pb-2">
								{{ quiz.instruction || 'Выберите ответ' }}
							</legend>
							<label
								class="option"
								v-for="option in current.options"
								:key="option"
							>
								<input
									type="radio"
									name="choice"
									:value="option"
									v-model="reply"
								/>
								<span>{{ option }}</span>
							</label>
						</fieldset>
						<label v-else>
							{{ quiz.instruction || 'Впишите ответ' }}
							<input
								ref="input"
								v-model="reply"
								aria-describedby="front"
								class="field"
								placeholder="Ваш ответ"
								maxlength="250"
								:readonly="busy"
								autocomplete="off"
								autocapitalize="off"
								:spellcheck="false"
							/>
						</label>
						<div class="between">
							<button
								type="button"
								class="link"
								:disabled="busy"
								@click="advance(true)"
							>
								Не знаю
							</button>
							<Button
								type="submit"
								variant="solid"
								size="lg"
								:disabled="busy || !reply.trim()"
							>
								{{ position + 1 === order.length ? 'Завершить' : 'Далее' }}
								<template #suffix
									><span class="lucide-arrow-right size-4"
								/></template>
							</Button>
						</div>
					</form>
				</template>
				<section v-else class="panel stack" aria-live="polite">
					<h2>Верно {{ correct }} из {{ order.length }}</h2>
					<p v-if="homework && !quiz.preview">
						Результат сохранён. Повтор не меняет его. Чтобы сдать ДЗ, вернитесь
						к работе и нажмите «Передать на проверку».
					</p>
					<div class="inline-row">
						<Button v-if="missed.length" variant="solid" @click="start(missed)"
							>Повторить ошибки ({{ missed.length }})</Button
						>
						<Button @click="start()">Пройти заново</Button>
						<router-link class="link" :to="back.route">{{
							homework ? 'Вернуться к ДЗ' : 'Все квизы'
						}}</router-link>
					</div>
				</section>
				<div ref="feedbackPanel" aria-live="polite" aria-atomic="true">
					<section
						v-if="last"
						class="muted stack feedback"
						:class="{ accepted: accepted(last.result) }"
					>
						<div class="between">
							<strong :class="accepted(last.result) ? 'correct' : 'warn'">{{
								labels[last.result]
							}}</strong>
							<b>{{ last.prompt }}</b>
						</div>
						<p v-if="last.reply">Ваш ответ — {{ last.reply }}</p>
						<div>
							<small>{{
								last.answers.length === 1
									? 'Правильный ответ'
									: 'Все правильные ответы'
							}}</small>
							<ul class="mt-1 flex flex-wrap gap-2">
								<li v-for="item in last.answers" :key="item">{{ item }}</li>
							</ul>
						</div>
					</section>
				</div>
			</template>
		</main>
	</div>
</template>
<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { Button, usePageMeta } from 'frappe-ui'
import PageHeader from '@/components/Layouts/pages/PageHeader.vue'
import '@/components/Study/study.css'
import {
	answer,
	message,
	practice,
	type Exercise,
	type Feedback,
	type Mode,
} from './api'

const props = defineProps<{ deck: string; homework?: string; mode?: Mode }>()
const back = computed(() =>
	props.homework
		? {
				label: 'Домашняя работа',
				route: {
					name: 'HomeworkDetail',
					params: { assignmentID: props.homework },
				},
		  }
		: { label: 'Квизы', route: { name: 'Flashcards' } }
)
const quiz = ref<Exercise>()
usePageMeta(() => ({ title: quiz.value?.title || 'Квизы' }))
const labels = {
	exact: 'Верно',
	typo: 'Засчитано с опечаткой',
	wrong: 'Неверно',
	skipped: 'Пропущено',
}
const accepted = (result: Feedback['result']) =>
	result === 'exact' || result === 'typo'
const input = ref<HTMLInputElement>()
const feedbackPanel = ref<HTMLElement>()
const error = ref('')
const busy = ref(false)
const order = ref<number[]>([])
const missed = ref<number[]>([])
const position = ref(0)
const correct = computed(() => position.value - missed.value.length)
const current = computed(() => quiz.value?.cards[order.value[position.value]])
const reply = ref('')
const last = ref<Feedback & { prompt: string; reply: string }>()
let generation = 0

function focusCard() {
	// Keep the virtual keyboard from covering the previous answer on small screens.
	if (window.matchMedia?.('(pointer: coarse)').matches) {
		input.value?.blur()
		feedbackPanel.value?.scrollIntoView({ block: 'nearest' })
	} else {
		input.value?.focus()
	}
}

function start(indices?: number[]) {
	order.value = indices ?? quiz.value!.cards.map((_, i) => i)
	position.value = 0
	missed.value = []
	reply.value = ''
	last.value = undefined
	nextTick(focusCard)
}

async function load() {
	const token = ++generation
	error.value = ''
	busy.value = false
	quiz.value = undefined
	try {
		const data = await practice(props.deck, props.homework, props.mode)
		if (token !== generation) return
		quiz.value = data
		start()
		const results = data.results || []
		position.value = results.length
		missed.value = results.flatMap((result, i) => (accepted(result) ? [] : [i]))
	} catch (e) {
		if (token === generation) error.value = message(e)
	}
}
watch(() => [props.deck, props.homework, props.mode], load, { immediate: true })

async function advance(skip: boolean) {
	if (
		busy.value ||
		!quiz.value ||
		!current.value ||
		(!skip && !reply.value.trim())
	)
		return
	const token = generation
	const index = order.value[position.value]
	const prompt = current.value.prompt
	const value = skip ? '' : reply.value.trim()
	busy.value = true
	error.value = ''
	try {
		const feedback = await answer(quiz.value, index, value)
		if (token !== generation) return
		last.value = { ...feedback, prompt, reply: value }
		if (!accepted(feedback.result)) missed.value.push(index)
		position.value++
		reply.value = ''
		nextTick(focusCard)
	} catch (e) {
		if (token === generation) error.value = message(e)
	} finally {
		if (token === generation) busy.value = false
	}
}
</script>
<style scoped>
.study.practice {
	max-width: 720px;
}
.formula {
	display: grid;
	place-items: center;
	min-height: 110px;
	text-align: center;
	font-size: clamp(23px, 4vw, 36px);
	font-weight: 550;
	line-height: 1.35;
	overflow-wrap: anywhere;
}
.practice .option {
	display: flex;
	align-items: center;
	gap: 12px;
	padding: 12px 14px;
	border: 1px solid var(--outline-gray-2);
	border-radius: 9px;
	cursor: pointer;
}
.option:has(input:checked) {
	background: var(--surface-teal-1);
	border-color: var(--ink-teal-6);
}
.option input {
	flex-shrink: 0;
	accent-color: var(--ink-teal-7);
}
.practice input {
	font-size: 16px;
}
progress {
	display: block;
	width: 100%;
	height: 5px;
	margin-top: 8px;
	accent-color: var(--ink-teal-7);
	border: 0;
	border-radius: 6px;
	overflow: hidden;
}
progress::-webkit-progress-bar {
	background: var(--surface-gray-2);
}
progress::-webkit-progress-value {
	background: var(--ink-teal-7);
}
.study .feedback {
	gap: 8px;
	background: var(--surface-amber-1);
}
.study .feedback.accepted {
	background: var(--surface-green-1);
}
.feedback li {
	background: var(--surface-base);
	padding: 4px 9px;
	border-radius: 7px;
	max-width: 100%;
}
@media (max-width: 640px) {
	.formula {
		min-height: 70px;
	}
}
</style>
