<template>
	<div class="flex h-full min-w-0 flex-col overflow-y-auto">
		<PageHeader :breadcrumbs="[{ label: 'Квизы' }]">
			<template #actions>
				<Button
					v-if="canCreate"
					variant="solid"
					@click="router.push({ name: 'FlashcardNew' })"
				>
					<template #prefix><span class="lucide-plus size-4" /></template>
					Создать квиз
				</Button>
			</template>
		</PageHeader>
		<main class="study workspace stack library">
			<h1>Квизы</h1>
			<p class="meta">
				Впишите или выберите один ответ и нажмите «Далее». Вы сразу увидите все
				правильные варианты.
			</p>
			<p v-if="loading">Загрузка…</p>
			<div v-else-if="error" role="alert" class="error">
				{{ error }} <Button @click="load">Повторить</Button>
			</div>
			<p v-else-if="!decks.length" class="muted">Здесь пока нет квизов.</p>
			<div v-else class="grid gap-4 md:grid-cols-2">
				<article
					v-for="deck in decks"
					:key="deck.name"
					class="panel flex flex-col gap-4"
				>
					<div class="between">
						<div class="inline-row accent">
							<span class="lucide-layers size-5" />Карточек —
							{{ deck.card_count }}
						</div>
						<span v-if="!deck.published" class="badge">Черновик</span>
					</div>
					<div class="grow">
						<h2>{{ deck.title }}</h2>
						<p class="meta pt-2">{{ deck.instruction }}</p>
						<label v-if="deck.has_choices" class="block pt-3">
							Способ ответа
							<select class="field" v-model="deck.answer_mode">
								<option value="manual">Ввод вручную</option>
								<option value="choice">Выбор варианта ответа</option>
							</select>
						</label>
					</div>
					<div class="between">
						<Button
							variant="solid"
							@click="
								router.push({
									name: 'FlashcardPlay',
									params: { deck: deck.name },
									query: deck.has_choices ? { mode: deck.answer_mode } : {},
								})
							"
							>Начать
							<template #suffix
								><span class="lucide-arrow-right size-4"
							/></template>
						</Button>
						<Button
							v-if="canCreate && deck.published"
							@click="
								router.push({
									name: 'HomeworkNew',
									query: { deck: deck.name, mode: deck.answer_mode },
								})
							"
							>В домашку</Button
						>
						<Button
							v-if="deck.editable && !readonly"
							variant="outline"
							@click="
								router.push({
									name: 'FlashcardEdit',
									params: { deck: deck.name },
								})
							"
							>Редактировать</Button
						>
					</div>
				</article>
			</div>
		</main>
	</div>
</template>
<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Button, usePageMeta } from 'frappe-ui'
import PageHeader from '@/components/Layouts/pages/PageHeader.vue'
import '@/components/Study/study.css'
import { catalog, message, type Summary } from './api'

usePageMeta(() => ({ title: 'Квизы' }))
const router = useRouter()
const readonly = window.read_only_mode
const canCreate = ref(false)
const decks = ref<Summary[]>([])
const loading = ref(true)
const error = ref('')
async function load() {
	loading.value = true
	error.value = ''
	try {
		const data = await catalog()
		canCreate.value = data.can_create && !readonly
		decks.value = data.decks
	} catch (e) {
		error.value = message(e)
	} finally {
		loading.value = false
	}
}
onMounted(load)
</script>
<style scoped>
.study.library {
	max-width: 1000px;
}
</style>
