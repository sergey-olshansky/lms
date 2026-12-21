<template>
	<HomeworkStep open v-show="!previewOpen && !assignDialogOpen" :title="formTitle" @update:open="close">
		<template #header-action>
			<button v-if="canManage" class="hw-link" type="button" data-testid="homework-save"
				:disabled="keysBusy || saving" @click="saveHomework(false)">
				{{ isNew && !savedName ? __('Save draft') : __('Save') }}
			</button>
		</template>
		<template #default>
			<div v-if="!canManage" class="p-4 text-base text-ink-gray-6">
				{{ __('You are not permitted to manage homework.') }}
			</div>
			<div v-else data-testid="homework-fields" class="hw-ui hw-form">
				<div>
					<FormControl
						v-model="form.title"
						:label="__('Title')"
						:required="true"
						maxlength="140"
					/>
				</div>
				<section class="space-y-2">
					<h3>{{ __('Comment for the student') }}</h3>
					<RichTextEditor
						v-if="richDetails"
						:content="form.details"
						:editable="true"
						:fixedMenu="true"
						:uploadArgs="{ private: true }"
						@change="(value) => (form.details = value)"
					/>
					<FormControl
						v-else
						type="textarea"
						v-model="form.details"
						:aria-label="__('Comment for the student')"
						rows="3"
						:placeholder="__('What should the student pay attention to?')"
					/>
					<div class="flex flex-wrap items-center justify-between gap-2">
						<button
							type="button"
							class="text-xs text-ink-gray-7 underline"
							data-testid="details-mode-toggle"
							@click="richDetails = !richDetails"
						>
							{{ richDetails ? __('Switch to plain text') : __('Format with the rich text editor') }}
						</button>
						<Button v-if="!savedName" variant="outline" :loading="saving" @click="saveHomework(false, true)">
							<template #prefix><span class="lucide-paperclip size-4" /></template>
							{{ __('Save draft and attach files') }}
						</Button>
					</div>
					<HomeworkTeacherMaterials v-if="savedName" ref="materials" :homework="savedName" class="bg-surface-base" />
				</section>
				<section class="space-y-2">
					<h3>{{ __('Tasks') }}</h3>
					<div class="space-y-2">
						<p
							v-if="!hasTasks"
							class="px-4 py-4 text-sm text-ink-gray-6"
							data-testid="homework-no-materials"
						>
							{{ __('Add a task to assign this homework.') }}
						</p>
						<div v-if="form.require_solution" class="hw-row rounded-4 bg-surface-gray-1 px-2 py-2">
							<span class="lucide-file-up size-4 text-ink-gray-6" aria-hidden="true" />
							<span class="flex-1 text-sm text-ink-gray-9">{{ __('Submit a solution file') }}</span>
							<button
								type="button"
								class="rounded-4 p-1 text-ink-gray-6 hover:bg-surface-gray-2"
								:aria-label="__('Remove file task')"
								@click="form.require_solution = false"
							>
								<span class="lucide-x block size-4" />
							</button>
						</div>
						<div
							v-for="(item, index) in form.items"
							:key="`${item.source_type}:${item.name}`"
							class="hw-row rounded-4 bg-surface-gray-1 px-2 py-2"
						>
							<span class="shrink-0 text-ink-gray-5">
								<span
									class="block size-4"
									:class="typeIcon(item.source_type)"
									aria-hidden="true"
								/>
							</span>
							<span class="min-w-0 flex-1">
								<span
									class="block truncate text-sm text-ink-gray-9"
									:title="item.path"
								>
									{{ item.source_type === 'Flashcards' ? 'Квиз · ' : '' }}{{ item.title }}
								</span>
								<select v-if="item.source_type === 'Flashcards'" v-model="item.answer_mode"
									:aria-label="'Способ ответа · ' + item.title" class="mt-1 w-full max-w-56 rounded border-0 bg-surface-base py-1 text-xs">
									<option value="manual">Ввод вручную</option>
									<option value="choice" :disabled="!canChoose(item)">Выбор варианта ответа</option>
								</select>
							</span>
							<router-link
								v-if="item.route"
								:to="itemRoute(item.route)"
								class="shrink-0 text-xs text-ink-gray-5 underline"
								:data-testid="`preview-${item.name}`"
								v-external
							>
								{{ __('Open') }}
							</router-link>
							<button
								type="button"
								class="rounded-4 p-1 text-ink-gray-5 transition-colors hover:bg-surface-gray-2 hover:text-ink-gray-7"
								:aria-label="__('Remove')"
								@click="removeItem(index)"
							>
								<span class="block size-4 lucide-x" />
							</button>
						</div>
					</div>
					<p v-if="form.items.length" class="hw-muted">{{ __('Students can hand in unfinished work. Files are optional.') }}</p>
					<div v-if="!form.require_solution" class="hw-row flex-wrap">
						<button type="button" class="hw-outline" @click="openPicker">
							<span class="lucide-plus size-4" />{{ __('From courses') }}
						</button>
						<button type="button" class="hw-outline" @click="toggleDecks" :aria-expanded="showDecks">
							<span class="lucide-layers size-4" />Добавить квиз
						</button>
						<button v-if="!hasTasks" type="button" class="hw-outline" @click="form.require_solution = true">
							<span class="lucide-plus size-4" />{{ __('Solution as a file') }}
						</button>
					</div>
					<div v-if="showDecks && !form.require_solution" class="hw-surface grid max-h-72 gap-2 overflow-y-auto">
						<p v-if="catalog.loading" class="hw-muted">Загрузка квизов…</p>
						<button v-else-if="catalog.error" type="button" class="hw-outline" @click="catalog.reload()">Не удалось загрузить. Повторить</button>
						<p v-else-if="!decks.length" class="hw-muted">Нет опубликованных квизов.</p>
						<button v-for="deck in decks" :key="deck.name" type="button"
							class="hw-row rounded px-2 py-2 text-start hover:bg-surface-gray-2 disabled:opacity-60"
							:disabled="alreadyAdded(deck)" @click="addDeck(deck)">
							<span :class="alreadyAdded(deck) ? 'lucide-check' : 'lucide-plus'" class="size-4 shrink-0" />
							<span class="min-w-0 flex-1">{{ deck.title }}</span>
							<span class="hw-small">{{ deck.card_count }} карт.</span>
						</button>
					</div>
				</section>
				<HomeworkTopicPicker v-model="form.group" />
				<HomeworkKeys
					doctype="LMS Homework"
					:docname="savedName"
					@busy="keysBusy = $event"
				>
					<Button variant="subtle" :loading="saving" @click="saveHomework(false, true)">
						Сохранить черновик и прикрепить ответы
					</Button>
				</HomeworkKeys>
				<div class="hw-actions">
					<button class="hw-outline" @click="previewOpen = true">
						<span class="lucide-eye size-4" />{{ __('Student preview') }}
					</button>
					<button data-testid="homework-save-assign" class="hw-primary"
						:disabled="keysBusy || !hasTasks || saving || !form.title.trim()" @click="saveHomework(true)">
						{{ __('Proceed to assignment') }}<span class="lucide-arrow-right size-4" />
					</button>
				</div>
			</div>
			<HomeworkMaterialPicker
				:open="pickerOpen"
				:courses="courses.data || []"
				:courses-loading="Boolean(courses.loading)"
				:initial-items="form.items"
				@confirm="onPickerConfirm"
				@cancel="pickerOpen = false"
			/>

		</template>
	</HomeworkStep>
	<HomeworkStep v-model:open="previewOpen" :title="__('Student preview')">
		<div class="hw-ui hw-form">
			<div class="hw-row flex-wrap">
				<h1>{{ form.title || __('Homework') }}</h1>
				<HomeworkStatus :work="{ status: 'To Do' }" />
			</div>
			<HomeworkComment :text="form.details" formatted />
			<div v-if="materials?.rows?.length">
				<h3 class="mb-1 font-semibold">{{ __('Teacher materials') }}</h3>
				<p v-for="file in materials.rows" :key="file.name" class="break-words text-sm">{{ file.file_name }}</p>
			</div>
			<h3 class="font-semibold">{{ __('Tasks') }}</h3>
			<ul class="space-y-2">
				<li v-for="(item,i) in form.items" :key="item.source_type + item.name" class="hw-row" :class="i ? 'min-h-10' : 'hw-surface'">
					<span class="size-4 shrink-0" :class="typeIcon(item.source_type)" />{{ item.title }}
				</li>
				<li v-if="form.require_solution" class="px-3 py-2">{{ __('Submit a solution file') }}</li>
				<li v-if="!hasTasks" class="px-3 py-2">{{ __('No materials') }}</li>
			</ul>
		</div>
	</HomeworkStep>
	<HomeworkAssignDialog
		inline
		:open="assignDialogOpen"
		:homework="savedName"
		:preset-days="Number(form.days)"
		:preset-student="String(route.query.student || '')"
		@done="onAssigned"
		@cancel="assignDialogOpen = false"
	/>
</template>

<script setup>
import HomeworkTopicPicker from '@/components/HomeworkTopicPicker.vue'
import HomeworkStatus from '@/components/HomeworkStatus.vue'
import HomeworkComment from '@/components/HomeworkComment.vue'
import { Button, FormControl, createResource, toast } from 'frappe-ui'
import { computed, inject, nextTick, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute } from 'vue-router'
import HomeworkStep from '@/components/HomeworkStep.vue'
import HomeworkMaterialPicker from '@/components/Modals/HomeworkMaterialPicker.vue'
import HomeworkKeys from '@/components/HomeworkKeys.vue'
import HomeworkTeacherMaterials from '@/components/HomeworkTeacherMaterials.vue'
import RichTextEditor from '@/components/RichTextEditor.vue'
import HomeworkAssignDialog from '@/components/Modals/HomeworkAssignDialog.vue'
import { useFormRoute } from '@/composables/useFormRoute'
import { lessonRouteParams } from '@/utils/homeworkSelection'
import { resourceErrorMessage } from '@/utils/resource'

const props = defineProps({ homeworkID: { type: String, default: 'new' } })
const emit = defineEmits(['created'])

const user = inject('$user')
const route = useRoute()
const { close, saveAndReplace } = useFormRoute({ name: 'HomeworkLibrary' })

const isNew = computed(() => !props.homeworkID || props.homeworkID === 'new')
const formTitle = computed(() =>
	isNew.value ? __('Create homework') : __('Edit homework')
)

const canManage = computed(() =>
	Boolean(user.data?.is_moderator || user.data?.is_instructor)
)

const form = reactive({
	title: '',
	days: 7,
	details: '',
	group: String(route.query.group || ''),
	items: [],
	require_solution: false,
})

// E05: an existing rich-text description opens in the editor; a plain-text
// draft keeps the textarea until the teacher opts into formatting.
const richDetails = ref(false)
const previewOpen = ref(false)
const materials = ref(null)
const hasTasks = computed(() => form.items.length > 0 || form.require_solution)

const courses = createResource({
	url: 'lms.lms.homework_api.get_homework_courses',
})

const existing = createResource({
	url: 'lms.lms.homework_api.get_homework',
	makeParams: () => ({ name: props.homeworkID }),
	onSuccess(data) {
		hydrating.value = true
		savedName.value = data.name
		form.title = data.title
		form.days = data.days
		form.details = data.details || ''
		form.group = data.group || ''
		form.require_solution = Boolean(data.require_solution && !data.items.length)
		richDetails.value = /<[a-z][\s\S]*>/i.test(form.details)
		form.items = data.items.map((item) => ({
			source_type: item.source_type,
			answer_mode: item.answer_mode || undefined,
			name: item.name,
			course: item.course,
			title: item.label,
			chapter: '',
			path: item.path,
			route: item.route || null,
		}))
		nextTick(() => {
			hydrating.value = false
			dirty.value = false
		})
	},
})
if (!isNew.value) existing.reload()

// Hydration itself must not read as edits: the dirty flag is raised by user
// input only, so opening an existing compilation and leaving is silent.
const hydrating = ref(!isNew.value)
const dirty = ref(false)
watch(
	form,
	() => {
		if (!hydrating.value) dirty.value = true
	},
	{ deep: true }
)

// The app-level "unsaved changes" warning for this form: leaving with edits in
// flight asks once, and a completed save clears the flag (spec 3.3).
onBeforeRouteLeave(() => {
	if (dirty.value && !suppressLeaveGuard.value) {
		return window.confirm(__('You have unsaved changes. Leave anyway?'))
	}
	return true
})
const suppressLeaveGuard = ref(false)

const showDecks = ref(false)
const decks = computed(() => (catalog.data?.decks || []).filter(deck => deck.published))
const alreadyAdded = deck => form.items.some(item => item.source_type === 'Flashcards' && item.name === deck.name)
const canChoose = item => decks.value.some(deck => deck.name === item.name && deck.has_choices)
const addDeck = (deck, mode = deck.answer_mode) => {
	if (form.require_solution || alreadyAdded(deck)) return
	form.items.push({
		source_type: 'Flashcards', name: deck.name, title: deck.title,
		answer_mode: mode === 'choice' && deck.has_choices ? 'choice' : 'manual',
		course: '', chapter: '', path: 'Квизы / ' + deck.title,
		route: { type: 'flashcards', deck: deck.name },
	})
	if (!form.title.trim()) form.title = deck.title
}
let requestedDeck = isNew.value && route.query.deck
const catalog = createResource({
	url: 'lms.lms.flashcards.catalog',
	onSuccess(data) {
		if (!requestedDeck) return
		const found = data.decks.find(deck => deck.name === requestedDeck && deck.published)
		requestedDeck = null
		if (found) addDeck(found, route.query.mode)
		else toast.error('Квиз недоступен. Выберите опубликованный квиз.')
	},
	onError() { showDecks.value = true },
})
if (requestedDeck || !isNew.value) catalog.reload()
const toggleDecks = () => {
	showDecks.value = !showDecks.value
	if (showDecks.value && !catalog.data && !catalog.loading) catalog.reload()
}

const pickerOpen = ref(false)
const openPicker = () => {
	if (!courses.data) courses.reload()
	pickerOpen.value = true
}

// Only "Add selected" mutates the composition, and it REPLACES the whole set
// (R13): unchecking an attached material removes it. A cancelled picker changes
// nothing (A08). Parent-and-child picks arrive deduped by key (A07).
const onPickerConfirm = (entries) => {
	const seen = new Set()
	form.items = entries.filter((entry) => {
		const key = `${entry.source_type}:${entry.name}`
		if (seen.has(key)) return false
		seen.add(key)
		return true
	})
	pickerOpen.value = false
}

const removeItem = (index) => {
	form.items.splice(index, 1)
}

const typeIcon = (type) => {
	if (type === 'Flashcards') return 'lucide-layers'
	if (type === 'Quiz') return 'lucide-circle-help'
	if (type === 'Assignment') return 'lucide-pencil'
	if (type === 'Folder') return 'lucide-images'
	return 'lucide-file-text'
}

// The teacher can view a source before issuing (R18): lesson numbers, quiz and
// assignment pages come from the server-provided route of each stored item.
const itemRoute = (route) => {
	if (!route) return null
	if (route.type === 'lesson' && route.number) {
		return {
			name: 'Lesson',
			params: {
				courseName: route.course,
				...lessonRouteParams(route.number),
			},
		}
	}
	if (route.type === 'flashcards') {
		const item = form.items.find(item => item.source_type === 'Flashcards' && item.name === route.deck)
		return { name: 'FlashcardPlay', params: { deck: route.deck }, query: { mode: item?.answer_mode } }
	}
	if (route.type === 'quiz') {
		return { name: 'QuizPage', params: { quizID: route.quiz } }
	}
	if (route.type === 'assignment') {
		return {
			name: 'AssignmentSubmission',
			params: { assignmentID: route.assignment, submissionName: 'new' },
		}
	}
	if (route.type === 'folder' && route.folder) {
		// Task #41: the real gallery page inside the course, not a copy.
		return {
			name: 'CourseFolder',
			params: { courseName: route.course, folderName: route.folder },
		}
	}
	return null
}

const save = createResource({
	url: 'lms.lms.homework_api.save_homework',
	makeParams: () => ({
		// R14: after the first save of a new compilation, this form edits the
		// created record -- cancelling the assign dialog and saving again must
		// update the same template, never spawn a second one.
		name:
			props.homeworkID && props.homeworkID !== 'new'
				? props.homeworkID
				: savedName.value || null,
		title: form.title,
		days: Number(form.days),
		details: form.details,
		group: form.group || null,
		items: form.items,
		require_solution: Boolean(form.require_solution),
	}),
	onSuccess(data) {
		savedName.value = data.name
		dirty.value = false
		toast.success(__('Homework saved'))
		emit('created')
		if (pendingAssign.value) {
			assignDialogOpen.value = true
		} else if (!pendingStay.value) {
			suppressLeaveGuard.value = true
			saveAndReplace({ name: 'HomeworkLibrary' })
		}
	},
	onError(err) {
		toast.error(resourceErrorMessage(err, __('Error')))
		console.error(err)
	},
})

const saving = computed(() => Boolean(save.loading))
const pendingAssign = ref(false)
const pendingStay = ref(false)
const keysBusy = ref(false)
const savedName = ref('')
const assignDialogOpen = ref(false)

const saveHomework = (andAssign, stayOpen = false) => {
	if (!canManage.value) return
	if (!String(form.title || '').trim()) {
		toast.error(__('Title is required'))
		return
	}
	// U03: the input caps typing at 140, this caps paste/drag the same way the
	// server's Data field does -- both must agree on one limit.
	if (String(form.title || '').length > 140) {
		toast.error(__('Title cannot exceed 140 characters'))
		return
	}
	const days = Number(form.days)
	if (!Number.isInteger(days) || days < 1) {
		toast.error(__('Number of days must be a whole number of at least 1'))
		return
	}
	pendingAssign.value = andAssign
	pendingStay.value = stayOpen
	save.submit()
}

const onAssigned = (result) => {
	assignDialogOpen.value = false
	suppressLeaveGuard.value = true
	saveAndReplace(
		result?.name
			? { name: 'HomeworkDetail', params: { assignmentID: result.name } }
			: { name: 'HomeworkExecution' }
	)
}
</script>
