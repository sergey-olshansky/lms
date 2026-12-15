<template>
	<Dialog :open="true" size="md" :title="__('Accept homework')" @update:open="!$event && close()">
		<template #default>
			<div class="hw-ui hw-dialog" data-testid="accept-homework-dialog">
				<div>
					<h3>{{ work.title }}</h3>
					<p class="hw-muted">{{ work.student_name }} · {{ __('{0} of {1} items completed').format(String(progress.completed), String(progress.total)) }}</p>
				</div>
				<div v-if="missing.length" class="hw-surface">
					<strong>{{ __('Remaining tasks') }}</strong>
					<ul class="my-2 max-h-40 list-disc overflow-auto ps-6">
						<li v-for="(label, i) in missing" :key="i">{{ label }}</li>
					</ul>
					<p>{{ __('Progress is kept. The student will no longer be able to edit the solution.') }}</p>
				</div>
				<p v-else-if="override">{{ __('The student has not submitted this version yet. Accepting will close it for editing.') }}</p>
				<FormControl type="textarea" v-model="comment" :rows="3" :label="__('Review comment (optional)')" />
			</div>
		</template>
		<template #actions>
			<div class="hw-ui hw-actions">
				<button type="button" class="hw-link" :disabled="saving" @click="close">{{ __('Cancel') }}</button>
				<button type="button" class="hw-primary" data-testid="confirm-accept" :disabled="saving" @click="confirm">
					{{ missing.length ? __('Accept anyway') : __('Accept homework') }}
				</button>
			</div>
		</template>
	</Dialog>
</template>
<script setup>
import { computed, ref } from 'vue'
import { Dialog, FormControl, call, toast } from 'frappe-ui'
import { mayAccept, pendingRequirement, fileOnly, workProgress } from '@/utils/homeworkUI'
import { resourceErrorMessage } from '@/utils/resource'

const props = defineProps({ work: { type: Object, required: true } })
const emit = defineEmits(['close', 'accepted'])
const comment = ref('')
const saving = ref(false)
const progress = computed(() => workProgress(props.work))
const missing = computed(() => {
	const labels = props.work.requirements.filter(pendingRequirement).map(row => row.label)
	if (fileOnly(props.work) && !props.work.has_solution) labels.push(__('Required solution file is missing'))
	return labels
})
const override = computed(() => props.work.status !== 'Review' || missing.value.length > 0)
function close() {
	if (!saving.value) emit('close')
}
async function confirm() {
	if (saving.value || !props.work.viewer_can_teach || !mayAccept(props.work)) return
	saving.value = true
	try {
		await call('lms.lms.homework_api.accept_homework', {
			assignment: props.work.name,
			comment: comment.value.trim(),
			accept_anyway: override.value ? 1 : 0,
		})
		toast.success(__('Accepted homework'))
		emit('accepted')
	} catch (error) {
		toast.error(resourceErrorMessage(error, __('Error')))
	} finally {
		saving.value = false
	}
}
</script>
