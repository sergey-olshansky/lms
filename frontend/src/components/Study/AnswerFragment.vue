<template>
	<details class="study panel mb-4">
		<summary class="cursor-pointer font-medium">
			Фрагмент решения и комментарий ученику
		</summary>
		<form class="stack mt-3" @submit.prevent="save">
			<label
				>Задание
				<select class="field" v-model="index" :disabled="saving">
					<option v-for="(r, i) in rows" :key="r.name" :value="i">
						№ {{ r.source_number || r.quiz_position || r.idx }}
						{{ r.solution_fragment ? '· выделено' : '' }}
					</option>
				</select>
			</label>
			<label v-if="images.length"
				>Скриншот
				<select
					class="field"
					:disabled="saving"
					v-model="attachment"
					@change="box = []"
				>
					<option value="">Без фрагмента</option>
					<option v-for="file in images" :value="file.name" :key="file.name">
						{{ file.file_name }}
					</option>
				</select>
			</label>
			<template v-if="image">
				<small
					>Выделите ответ на снимке мышью или пальцем. Оригинал сохранится
					целиком.</small
				>
				<div
					class="picture"
					@pointerdown="start"
					@pointermove="move"
					@pointerup="end"
					@pointercancel="end"
				>
					<img
						@load="
							ratio = $event.target.naturalWidth / $event.target.naturalHeight
						"
						:src="safeUrl(image.file_url)"
						draggable="false"
						alt="Решение ученика"
					/>
					<span v-if="box.length" :style="selection" />
				</div>
				<button class="link" type="button" @click="box = [0, 0, 10000, 10000]">
					Весь снимок
				</button>
				<div v-if="valid" class="crop">
					<svg
						:viewBox="box.join(' ')"
						:style="{ aspectRatio: (ratio * box[2]) / box[3] }"
						preserveAspectRatio="none"
						aria-label="Выбранный фрагмент"
					>
						<image
							:href="safeUrl(image.file_url)"
							width="10000"
							height="10000"
							preserveAspectRatio="none"
						/>
					</svg>
				</div>
			</template>
			<label
				>Комментарий ученику<textarea
					class="field"
					v-model="note"
					:disabled="saving"
					maxlength="500"
					rows="2"
				/>
			</label>
			<p role="alert" v-if="error" class="error">{{ error }}</p>
			<Button
				type="submit"
				variant="solid"
				:loading="saving"
				:disabled="saving || (!!attachment && !valid)"
				>Сохранить к заданию № {{ row?.source_number || row?.quiz_position || row?.idx }}</Button
			>
		</form>
	</details>
</template>
<script setup>
import { computed, ref, watch } from 'vue'
import { Button, call, toast } from 'frappe-ui'
import { resourceErrorMessage } from '@/utils/resource'
import { safeUrl } from '@/utils/safeUrl'
import './study.css'
const props = defineProps({ files: Array, rows: Array, submission: String })
const ratio = ref(1),
	index = ref(0),
	box = ref([]),
	note = ref(''),
	attachment = ref(''),
	error = ref(''),
	saving = ref(false)
const row = computed(() => props.rows[index.value])
const images = computed(() =>
	props.files.filter(
		(f) =>
			f.file_url?.startsWith('/private/files/') &&
			/\.(png|jpe?g|webp)$/i.test(f.file_name)
	)
)
const image = computed(() =>
	images.value.find((f) => f.name === attachment.value)
)
const valid = computed(
	() => box.value.length === 4 && Math.min(...box.value.slice(2)) >= 50
)
watch(
	row,
	(r) => {
		let crop = {}
		try {
			crop = JSON.parse(r?.solution_fragment || '{}')
		} catch {}
		attachment.value = crop?.attachment || ''
		box.value = crop?.box || []
		note.value = r?.teacher_note || ''
		error.value = ''
	},
	{ immediate: true }
)
const pct = (n) => n / 100 + '%'
const selection = computed(() => {
	const [x, y, w, h] = box.value
	return { left: pct(x), top: pct(y), width: pct(w), height: pct(h) }
})
let origin
function point(e) {
	const r = e.currentTarget.getBoundingClientRect()
	const units = (n) => Math.min(10000, Math.max(0, Math.round(n * 10000)))
	return [
		units((e.clientX - r.left) / r.width),
		units((e.clientY - r.top) / r.height),
	]
}
function start(e) {
	if (!e.isPrimary || saving.value) return
	e.currentTarget.setPointerCapture(e.pointerId)
	origin = point(e)
	move(e)
}
function move(e) {
	if (!origin || !e.isPrimary) return
	const [x, y] = point(e),
		[a, b] = origin
	box.value = [Math.min(a, x), Math.min(b, y), Math.abs(a - x), Math.abs(b - y)]
}
function end(e) {
	if (e.isPrimary) {
		move(e)
		origin = null
	}
}
async function save() {
	if (saving.value || (attachment.value && !valid.value)) return
	saving.value = true
	error.value = ''
	try {
		const result = await call(
			'lms.lms.doctype.lms_quiz_submission.lms_quiz_submission.save_fragment',
			{
				submission: props.submission,
				row_name: row.value.name,
				attachment: attachment.value,
				box: box.value,
				note: note.value,
			}
		)
		Object.assign(row.value, result)
		toast.success('Сохранено')
	} catch (e) {
		error.value = resourceErrorMessage(e)
	} finally {
		saving.value = false
	}
}
</script>
<style scoped>
.picture {
	position: relative;
	touch-action: none;
	user-select: none;
	cursor: crosshair;
	max-width: 640px;
}
.picture img {
	display: block;
	width: 100%;
	pointer-events: none;
}
.picture span {
	position: absolute;
	outline: 2px solid var(--ink-blue-6);
	background: color-mix(in srgb, var(--ink-blue-6) 15%, transparent);
	pointer-events: none;
}
.crop {
	overflow: auto;
	max-height: 300px;
}
.crop svg {
	width: 100%;
	display: block;
}
</style>
