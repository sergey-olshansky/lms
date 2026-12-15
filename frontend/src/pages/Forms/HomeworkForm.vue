<template>
	<FormShell :title="formTitle" size="lg" @close="close">
		<template #default>
			<div v-if="!canManage" class="p-4 text-base text-ink-gray-6">
				{{ __('You are not permitted to manage homework.') }}
			</div>
			<div v-else data-testid="homework-fields" class="space-y-4 text-base">
				<div class="grid items-end gap-3 sm:grid-cols-2">
					<FormControl
						v-model="form.title"
						:label="__('Title')"
						:required="true"
						maxlength="140"
					/>
					<HomeworkTopicPicker v-model="form.group" />
				</div>
				<section class="space-y-2 rounded-5 bg-surface-orange-1 p-3">
					<h3 class="flex items-center gap-2 text-base font-semibold text-ink-orange-7">
						<span class="lucide-message-square-text size-4" aria-hidden="true" />
						{{ __('Comment for the student') }}
					</h3>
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
				<div class="rounded-4 border border-outline-gray-2">
					<div
						class="flex items-center justify-between gap-2 border-b border-outline-gray-2 px-4 py-2"
					>
						<h3 class="font-semibold text-ink-gray-9">{{ __('Tasks') }}</h3>
						<Button variant="subtle" size="sm" :aria-expanded="addingTask" @click="addingTask = !addingTask">
							<template #prefix><span class="lucide-plus size-4" /></template>
							{{ __('Add task') }}
						</Button>
					</div>
					<div v-if="addingTask" class="flex flex-wrap gap-2 border-b border-outline-gray-2 bg-surface-gray-1 p-3">
						<Button variant="outline" @click="addingTask = false; openPicker()">
							<template #prefix><span class="lucide-book-open size-4" /></template>
							{{ __('Add from courses') }}
						</Button>
						<Button v-if="!form.require_solution" variant="outline" @click="form.require_solution = true; addingTask = false">
							<template #prefix><span class="lucide-file-up size-4" /></template>
							{{ __('Submit a solution file') }}
						</Button>
					</div>
					<div class="divide-y divide-outline-gray-1">
						<p
							v-if="!hasTasks"
							class="px-4 py-4 text-sm text-ink-gray-6"
							data-testid="homework-no-materials"
						>
							{{ __('Add a task to assign this homework.') }}
						</p>
						<div v-if="form.require_solution" class="flex items-center gap-3 px-4 py-2">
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
							class="flex items-start gap-3 px-4 py-2"
						>
							<span class="mt-0.5 shrink-0 text-ink-gray-5">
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
									{{ item.title }}
								</span>
								<span
									class="block truncate text-xs text-ink-gray-5"
									:title="item.path"
								>
									{{ item.path }}
								</span>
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
				</div>
				<HomeworkKeys
					class="rounded-5 border border-outline-gray-2 p-3"
					doctype="LMS Homework"
					:docname="savedName"
					@busy="keysBusy = $event"
				>
					<Button variant="subtle" :loading="saving" @click="saveHomework(false, true)">
						Сохранить черновик и прикрепить ответы
					</Button>
				</HomeworkKeys>
				<Button variant="ghost" @click="previewOpen = true">
					<template #prefix><span class="lucide-eye size-4" /></template>
					{{ __('Student preview') }}
				</Button>
				<Dialog v-model:open="previewOpen" :title="__('Student preview')" size="lg">
					<template #default>
						<div class="space-y-4">
							<h2 class="break-words text-xl font-semibold">{{ form.title || __('Homework') }}</h2>
							<HomeworkComment :text="form.details" formatted />
							<div v-if="materials?.rows?.length">
								<h3 class="mb-1 font-semibold">{{ __('Teacher materials') }}</h3>
								<p v-for="file in materials.rows" :key="file.name" class="break-words text-sm">{{ file.file_name }}</p>
							</div>
							<h3 class="font-semibold">{{ __('Tasks') }}</h3>
							<ul class="divide-y divide-outline-gray-2 rounded-5 border border-outline-gray-2 text-sm">
								<li v-for="item in form.items" :key="item.source_type + item.name" class="px-3 py-2">{{ item.title }}</li>
								<li v-if="form.require_solution" class="px-3 py-2">{{ __('Submit a solution file') }}</li>
								<li v-if="!hasTasks" class="px-3 py-2">{{ __('No materials') }}</li>
							</ul>
						</div>
					</template>
					<template #actions><Button @click="previewOpen = false">{{ __('Back') }}</Button></template>
				</Dialog>
			</div>
			<HomeworkMaterialPicker
				:open="pickerOpen"
				:courses="courses.data || []"
				:courses-loading="Boolean(courses.loading)"
				:initial-items="form.items"
				@confirm="onPickerConfirm"
				@cancel="pickerOpen = false"
			/>

			<HomeworkAssignDialog
				:open="assignDialogOpen"
				:homework="savedName"
				:preset-days="Number(form.days)"
				:preset-student="String(route.query.student || '')"
				@done="onAssigned"
				@cancel="assignDialogOpen = false"
			/>
		</template>
		<template #actions>
			<div v-if="canManage" class="flex items-center justify-end gap-2">
				<HeaderButton icon="lucide-x" :label="__('Cancel')" @click="close" />
				<HeaderButton
					data-testid="homework-save"
					icon="lucide-save"
					:disabled="keysBusy"
					:label="isNew && !savedName ? __('Save draft') : __('Save')"
					variant="subtle"
					:loading="saving"
					@click="saveHomework(false)"
				/>
				<HeaderButton
					data-testid="homework-save-assign"
					:label="__('Proceed to assignment')"
					variant="solid"
					:disabled="keysBusy || !hasTasks"
					:loading="saving"
					@click="saveHomework(true)"
				/>
			</div>
		</template>
	</FormShell>
</template>

<script setup>
import HomeworkTopicPicker from '@/components/HomeworkTopicPicker.vue'
import HomeworkComment from '@/components/HomeworkComment.vue'
import { Button, Dialog, FormControl, createResource, toast } from 'frappe-ui'
import { computed, inject, nextTick, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute } from 'vue-router'
import FormShell from '@/components/FormShell.vue'
import HeaderButton from '@/components/HeaderButton.vue'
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
const addingTask = ref(false)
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
		form.require_solution = Boolean(data.require_solution)
		richDetails.value = /<[a-z][\s\S]*>/i.test(form.details)
		form.items = data.items.map((item) => ({
			source_type: item.source_type,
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
