<template>
	<div class="flex h-full min-w-0 flex-col overflow-y-auto">
		<PageHeader
			:breadcrumbs="[
				{ label: 'Квизы', route: { name: 'Flashcards' } },
				{ label: deck ? 'Редактирование' : 'Новый квиз' },
			]"
		>
			<template #actions>
				<Button
					v-if="draft"
					variant="solid"
					:disabled="saving"
					@click="submit"
					>{{ saving ? 'Сохранение…' : 'Сохранить' }}</Button
				>
			</template>
		</PageHeader>
		<div v-if="error" class="study top-error" role="alert">
			<span class="error">{{ error }}</span>
		</div>
		<main class="study workspace stack editor">
			<p v-if="!draft && !error">Загрузка…</p>
			<fieldset v-if="draft" class="stack min-w-0" :disabled="saving">
				<label
					>Название квиза
					<input
						class="field"
						v-model="draft.title"
						maxlength="140"
						placeholder="Например, тривиальные названия"
					/>
				</label>
				<label
					>Инструкция для ученика
					<input
						class="field"
						v-model="draft.instruction"
						maxlength="140"
						placeholder="Например, назовите вещество по формуле"
					/>
				</label>
				<div>
					<label
						>Способ ответа
						<select class="field" v-model="draft.answer_mode">
							<option value="manual">Ввод вручную</option>
							<option value="choice" :disabled="missing !== -1">
								Выбор варианта ответа
							</option>
						</select>
					</label>
					<p class="meta mt-1" v-if="missing !== -1">
						Для выбора ответа добавьте хотя бы один неправильный вариант в
						каждую карточку.
						<button type="button" class="link" @click="focusWrong(missing)">
							К карточке № {{ missing + 1 }}
						</button>
					</p>
					<p class="meta mt-1" v-else>
						В режиме выбора варианты перемешиваются. Достаточно выбрать один
						правильный.
					</p>
				</div>
				<label class="inline-row cursor-pointer">
					<input
						type="checkbox"
						v-model="draft.published"
						:true-value="1"
						:false-value="0"
					/>
					Показывать квиз ученикам
				</label>
				<div class="between">
					<h2>Карточки · {{ draft.cards.length }}</h2>
					<Button @click="add(0)">Добавить в начало</Button>
				</div>
				<p class="meta">
					Каждый вариант пишите с новой строки. Достаточно одного правильного
					ответа.
				</p>
				<article
					v-for="(card, i) in draft.cards"
					:key="card.id"
					class="panel stack"
				>
					<div class="between">
						<b>Карточка {{ i + 1 }}</b>
						<div class="flex">
							<button
								type="button"
								class="tool"
								:aria-label="'Выше, карточка ' + (i + 1)"
								:disabled="!i"
								@click="move(i, -1)"
							>
								<span class="lucide-chevron-up size-4" />
							</button>
							<button
								type="button"
								class="tool"
								:aria-label="'Ниже, карточка ' + (i + 1)"
								:disabled="i === draft.cards.length - 1"
								@click="move(i, 1)"
							>
								<span class="lucide-chevron-down size-4" />
							</button>
							<button
								type="button"
								class="tool"
								:aria-label="'Удалить карточку ' + (i + 1)"
								:disabled="draft.cards.length === 1"
								@click="remove(i)"
							>
								<span class="lucide-trash-2 size-4" />
							</button>
						</div>
					</div>
					<div class="grid gap-3 sm:grid-cols-2">
						<label class="sm:col-span-2"
							>Формула или вопрос
							<textarea
								:id="'prompt-' + card.id"
								class="field"
								rows="2"
								maxlength="500"
								v-model="card.prompt"
								placeholder="HCHO"
							/>
						</label>
						<label
							>Правильные варианты
							<textarea
								:id="'answers-' + card.id"
								class="field"
								:rows="Math.max(3, card.variants.split('\n').length)"
								v-model="card.variants"
								placeholder="Формальдегид&#10;Муравьиный альдегид"
							/>
						</label>
						<label
							>Неправильные варианты
							<textarea
								:id="'wrong-' + card.id"
								class="field"
								:rows="Math.max(3, card.wrong.split('\n').length)"
								v-model="card.wrong"
								placeholder="Например, ацетальдегид"
							/>
						</label>
					</div>
				</article>
				<div class="between">
					<Button variant="outline" @click="add(draft.cards.length)"
						>Добавить карточку</Button
					>
					<Button variant="solid" :disabled="saving" @click="submit"
						>Сохранить</Button
					>
				</div>
			</fieldset>
		</main>
	</div>
</template>
<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRouter } from 'vue-router'
import { Button, toast, usePageMeta } from 'frappe-ui'
import PageHeader from '@/components/Layouts/pages/PageHeader.vue'
import '@/components/Study/study.css'
import { catalog, edit, save, message, type Card, type Draft } from './api'

const props = defineProps<{ deck?: string }>()
const router = useRouter()
let nextId = 0
function row(card?: Card) {
	return {
		id: nextId++,
		prompt: card?.prompt || '',
		variants: card?.answers.join('\n') || '',
		wrong: card?.wrong?.join('\n') || '',
	}
}
type Form = Omit<Draft, 'cards'> & { cards: ReturnType<typeof row>[] }
const draft = ref<Form>()
const missing = computed(
	() => draft.value?.cards.findIndex((c) => !c.wrong.trim()) ?? -1
)
function focusWrong(index: number) {
	document.getElementById('wrong-' + draft.value!.cards[index].id)?.focus()
}
const saving = ref(false)
const error = ref('')
let initial = ''
usePageMeta(() => ({ title: draft.value?.title || 'Новый квиз' }))

function confirmLeave() {
	return (
		!saving.value &&
		(!draft.value ||
			initial === JSON.stringify(draft.value) ||
			window.confirm('Выйти без сохранения изменений?'))
	)
}
onBeforeRouteLeave(confirmLeave)
onBeforeRouteUpdate((to, from) => to.path === from.path || confirmLeave())

watch(
	() => props.deck,
	async (name, _, onCleanup) => {
		let active = true
		onCleanup(() => {
			active = false
		})
		error.value = ''
		draft.value = undefined
		try {
			if (window.read_only_mode || (!name && !(await catalog()).can_create)) {
				if (active) error.value = 'Редактирование недоступно.'
				return
			}
			const data = name
				? await edit(name)
				: {
						name: '',
						title: '',
						instruction: '',
						published: 0,
						answer_mode: 'manual' as const,
						version: '',
						cards: [],
				  }
			if (!active) return
			draft.value = { ...data, cards: name ? data.cards.map(row) : [row()] }
			initial = JSON.stringify(draft.value)
		} catch (e) {
			if (active) error.value = message(e)
		}
	},
	{ immediate: true }
)

function add(index: number) {
	const item = row()
	draft.value!.cards.splice(index, 0, item)
	nextTick(() => document.getElementById('prompt-' + item.id)?.focus())
}
function move(i: number, by: number) {
	const cards = draft.value!.cards
	cards.splice(i + by, 0, cards.splice(i, 1)[0])
}
function remove(i: number) {
	const cards = draft.value!.cards
	if (
		(cards[i].prompt || cards[i].variants || cards[i].wrong) &&
		!window.confirm('Удалить карточку ' + (i + 1) + '?')
	)
		return
	cards.splice(i, 1)
}
async function submit() {
	if (!draft.value || saving.value) return
	const form = draft.value
	error.value = ''
	if (!form.title.trim()) {
		error.value = 'Укажите название квиза.'
		return
	}
	if (form.answer_mode === 'choice' && missing.value !== -1) {
		error.value = 'Добавьте неправильный вариант или выберите ввод вручную.'
		focusWrong(missing.value)
		return
	}
	const cards = form.cards.map((c) => ({
		wrong: c.wrong
			.split('\n')
			.map((s) => s.trim())
			.filter(Boolean),
		prompt: c.prompt.trim(),
		answers: c.variants
			.split('\n')
			.map((s) => s.trim())
			.filter(Boolean),
	}))
	const i = cards.findIndex(
		(c) =>
			!c.prompt ||
			!c.answers.length ||
			[...c.answers, ...c.wrong].some((a) => a.length > 250)
	)
	if (i !== -1) {
		error.value =
			'Карточка № ' +
			(i + 1) +
			'. Нужны вопрос и хотя бы один ответ. Каждый вариант — до 250 символов.'
		document
			.getElementById(
				(cards[i].prompt ? 'answers-' : 'prompt-') + form.cards[i].id
			)
			?.focus()
		return
	}
	saving.value = true
	try {
		await save({ ...form, cards })
		initial = JSON.stringify(form)
		saving.value = false
		toast.success(
			form.published ? 'Квиз сохранён и доступен ученикам' : 'Черновик сохранён'
		)
		await router.replace({ name: 'Flashcards' })
	} catch (e) {
		error.value = message(e)
	} finally {
		saving.value = false
	}
}
</script>
<style scoped>
.study.editor {
	max-width: 900px;
}
.top-error {
	position: sticky;
	top: 3.5rem;
	z-index: 1;
	background: var(--surface-base);
	padding: 10px 20px;
}
textarea {
	resize: vertical;
	line-height: 1.55;
}
</style>
