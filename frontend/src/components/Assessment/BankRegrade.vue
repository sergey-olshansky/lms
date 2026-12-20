<template>
	<section class="mb-4 space-y-3 rounded-6 border border-outline-gray-2 p-4">
		<button class="lms-quiz-secondary" :disabled="disabled || busy" @click="calculate">
			Пересчитать по исправленным ключам
		</button>
		<p v-if="message" role="status">{{ message }}</p>
		<template v-if="preview?.changes.length">
			<p>Итоговый балл {{ preview.before }} → {{ preview.after }}. Ручные оценки сохранятся.</p>
			<ul>
				<li v-for="change in preview.changes" :key="change.row">
					№ {{ change.number }} · {{ change.before }} → {{ change.after }}
				</li>
			</ul>
			<div class="flex flex-wrap gap-2">
				<button class="lms-quiz-primary" :disabled="disabled || busy" @click="apply">
					Подтвердить изменение баллов
				</button>
				<button class="lms-quiz-secondary" :disabled="busy" @click="preview = null">Отмена</button>
			</div>
		</template>
	</section>
</template>
<script setup>
import { ref, watch } from 'vue'
import { call } from 'frappe-ui'
import { resourceErrorMessage } from '@/utils/resource'

const props = defineProps({ submission: String, disabled: Boolean })
const emit = defineEmits(['updated'])
const busy = ref(false)
const message = ref('')
const preview = ref(null)
watch(() => [props.disabled, props.submission], () => { preview.value = null; message.value = '' })
async function calculate() {
	await request('preview')
}
async function apply() {
	if (preview.value?.changes.length) await request('apply', preview.value.version)
}
async function request(action, version) {
	if (props.disabled || busy.value) return
	busy.value = true
	message.value = ''
	preview.value = null
	try {
		const submission = props.submission
		const result = await call('lms.lms.laboratory.regrade.' + action, {
			submission, ...(version ? { version } : {}),
		})
		if (props.submission !== submission) return
		if (action === 'apply') {
			message.value = 'Баллы обновлены. Итог — ' + result.score
			emit('updated')
		} else if (!result) message.value = 'Для этого теста пересчёт недоступен.'
		else if (!result.changes.length) message.value = 'Нет автоматических оценок, требующих изменения.'
		else if (!props.disabled) preview.value = result
	} catch (error) {
		message.value = resourceErrorMessage(error, 'Не удалось пересчитать. Обновите данные.')
	} finally {
		busy.value = false
	}
}
</script>
