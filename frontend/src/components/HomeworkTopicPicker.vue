<template>
	<div class="flex min-w-0 flex-wrap items-end gap-2">
		<div class="min-w-0 flex-1">
			<Select
				v-model="topic"
				label="Topic folder"
				:options="options"
				:placeholder="options[0].label"
			/>
		</div>
		<Button @click="manage = true">
			<template #prefix><span class="lucide-folder-plus size-4" /></template>
			{{ __('Folders') }}
		</Button>
		<HomeworkGroupsDialog
			:open="manage"
			@close="manage = false"
			@changed="refresh"
		/>
	</div>
</template>

<script setup>
import { Button, createResource, toast } from 'frappe-ui'
import { computed, ref } from 'vue'
import Select from '@/components/Controls/Select.vue'
import HomeworkGroupsDialog from '@/components/Modals/HomeworkGroupsDialog.vue'
import { resourceErrorMessage } from '@/utils/resource'

const topic = defineModel({ type: String, default: '' })
const props = defineProps({ filter: Boolean })
const emit = defineEmits(['changed'])
const manage = ref(false)
const folders = createResource({
	url: 'lms.lms.homework_api.list_homework_groups',
	auto: true,
	onError(err) {
		toast.error(resourceErrorMessage(err, __('Error')))
	},
})
const options = computed(() => [
	{ label: props.filter ? __('All folders') : __('No folder'), value: '' },
	...(folders.data || [])
		.map(({ name, path }) => ({ label: path, value: name }))
		.sort((a, b) => a.label.localeCompare(b.label)),
])
defineExpose({ reload: () => folders.reload() })
const refresh = async (created) => {
	await folders.reload()
	if (created && !props.filter) {
		topic.value = created
		manage.value = false
	} else if (
		topic.value &&
		!options.value.some((o) => o.value === topic.value)
	) {
		topic.value = ''
	} else {
		emit('changed')
	}
}
</script>
