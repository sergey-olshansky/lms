import { ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest'
import StudyImport from '@/components/Study/StudyImport.vue'

const state = vi.hoisted(() => ({ call: vi.fn(), upload: vi.fn() }))
vi.mock('frappe-ui', () => ({
	Button: { template: '<button><slot/></button>' },
	FileUploadHandler: class {
		upload = state.upload
	},
	call: state.call,
	toast: {},
}))

const students = [
	{ name: 'first', full_name: 'Лена Смирнова' },
	{ name: 'second', full_name: 'Ира К.' },
	{ name: 'third', full_name: 'Ира К.' },
]
const work = () => ({
	student: 'Лена Смирнова',
	title: 'Вариант',
	date: '2026-12-01',
	cells: [
		{ n: 1, marks: 1, maximum: 1 },
		{ n: 3, marks: 0, maximum: 2 },
	],
	score: 1 as number | null,
	maximum: 3,
	warning: 'Проверьте задание № 3',
})
function ready(works = [work()]) {
	return {
		status: 'ready',
		today: '2026-12-15',
		students,
		works,
		groups: [{ name: 'g', title: 'Практика' }],
	}
}
function open(holdPageLayout = ref(false)) {
	return mount(StudyImport, {
		props: { member: 'first', initialGroup: 'g' },
		global: { provide: { holdPageLayout } },
	})
}
async function choose(w: ReturnType<typeof open>, name = 'оценки.xlsx') {
	const input = w.get('input[type=file]')
	Object.defineProperty(input.element, 'files', {
		configurable: true,
		value: [new File(['test'], name)],
	})
	await input.trigger('change')
}
const submit = (w: ReturnType<typeof open>) => w.get('footer button:last-child')
async function start(w: ReturnType<typeof open>) {
	await choose(w)
	await submit(w).trigger('click')
	await flushPromises()
}

describe('Teacher review of imported results', () => {
	beforeEach(() => {
		vi.stubGlobal('__', (text: string) => text)
		HTMLDialogElement.prototype.showModal = vi.fn()
		state.upload.mockReset().mockResolvedValue({ token: 'ticket' })
		state.call.mockReset()
	})
	afterEach(() => {
		vi.useRealTimers()
		vi.unstubAllGlobals()
	})
	it('waits for confirmation, preserves zero and posts only the selected, corrected work', async () => {
		vi.useFakeTimers()
		state.call
			.mockResolvedValueOnce({ status: 'pending' })
			.mockResolvedValueOnce(ready([work(), { ...work(), student: 'Ира К.' }]))
			.mockResolvedValueOnce({ imported: 1 })
		const w = open()
		await start(w)
		expect(state.upload).toHaveBeenCalledWith(
			expect.any(File),
			expect.objectContaining({
				upload_endpoint: '/api/method/lms.lms.study_import.upload',
			})
		)
		expect(w.text()).toContain('GLM разбирает')
		await vi.advanceTimersByTimeAsync(2100)
		await flushPromises()
		expect(state.call).toHaveBeenCalledTimes(2)
		const rows = w.findAll('article')
		expect((rows[0].get('select').element as HTMLSelectElement).value).toBe(
			'first'
		)
		expect((rows[1].get('select').element as HTMLSelectElement).value).toBe('')
		expect(submit(w).attributes('disabled')).toBeDefined()
		await rows[1].get('[aria-label="Исключить работу 2"]').trigger('click')
		expect(rows[0].text()).toContain('Проверьте задание')
		const marks = rows[0].findAll('input[aria-label="Баллы"]')[1]
		expect((marks.element as HTMLInputElement).value).toBe('0')
		await marks.setValue(3)
		expect(submit(w).attributes('disabled')).toBeDefined()
		await marks.setValue(1.5)
		expect(rows[0].text()).toContain('2.5 / 3')
		expect(rows[0].text()).toContain('В документе итог')
		await rows[0].get('input[maxlength]').setValue('Вариант 2')
		await submit(w).trigger('click')
		await flushPromises()
		expect(state.call).toHaveBeenLastCalledWith(
			'lms.lms.study_import.confirm',
			{
				token: 'ticket',
				group: 'g',
				works: [
					{
						member: 'first',
						title: 'Вариант 2',
						date: '2026-12-01',
						cells: [
							{ n: 1, marks: 1, maximum: 1 },
							{ n: 3, marks: 1.5, maximum: 2 },
						],
					},
				],
			}
		)
		expect(w.emitted('imported')).toEqual([[1]])
		w.unmount()
	})
	it('handles a total without inventing question numbers, and keeps edits on rejection', async () => {
		state.call
			.mockResolvedValueOnce(
				ready([{ ...work(), student: '', cells: [], date: '', score: null }])
			)
			.mockRejectedValueOnce({ messages: ['Повтор'] })
		const w = open()
		await start(w)
		expect(w.text()).toContain('Только итог')
		expect(submit(w).attributes('disabled')).toBeDefined()
		await w.get('input[type=date]').setValue('2026-12-14')
		await w.get('input[type=number]').setValue(0)
		await submit(w).trigger('click')
		await flushPromises()
		expect(state.call.mock.lastCall?.[1].works[0]).toMatchObject({
			member: 'first',
			cells: [],
			score: 0,
			maximum: 3,
		})
		expect(w.get('[role=alert]').text()).toContain('Повтор')
		expect(w.emitted('imported')).toBeUndefined()
		expect(
			(w.get('input[type=number]').element as HTMLInputElement).value
		).toBe('0')
		w.unmount()
	})
	it('reviews a large workbook, corrects disputed cells and preserves the exam maximum', async () => {
		const rows = Array.from({ length: 6 }, (_, i) => ({
			...work(),
			title: 'Пробник ' + (i + 1),
			student: i === 5 ? 'Лена Смирнова' : '',
			maximum: 56,
			work_maximum: 56,
			source: 'Пробники',
		}))
		rows[2].cells[0].marks = 2
		Object.assign(rows[2].cells[0], { source: 'F3' })
		Object.assign(rows[3].cells[1], { source: 'G5', marks: null })
		state.call
			.mockResolvedValueOnce(ready(rows))
			.mockResolvedValueOnce({ imported: 6 })
		const w = mount(StudyImport)
		await start(w)
		expect(w.findAll('article input')).toHaveLength(0)
		const cards = w.findAll('article')
		expect(cards[0].text()).toContain('1 / 56')
		const batch = w.find('fieldset > label select')
		await batch.setValue('second')
		await batch.setValue('third')
		expect(cards[0].text()).toContain('Ира К.')
		expect(cards[5].text()).toContain('Лена Смирнова')
		expect(submit(w).attributes('disabled')).toBeDefined()
		const jump = () => w.get('fieldset .muted button')
		expect(jump().text()).toContain('2')
		await jump().trigger('click')
		expect(cards[2].text()).toContain('F3')
		await cards[2].get('[aria-label="Баллы"]').setValue(1)
		expect(jump().text()).toContain('1')
		await jump().trigger('click')
		expect(cards[3].text()).toContain('G5')
		await cards[3].get('[aria-label="Удалить задание 3"]').trigger('click')
		expect(cards[3].text()).toContain('1 / 56')
		const maximum = cards[2].get('label input[type=number]')
		await maximum.setValue(2)
		expect(submit(w).attributes('disabled')).toBeDefined()
		await maximum.setValue(56)
		expect(submit(w).attributes('disabled')).toBeUndefined()
		await submit(w).trigger('click')
		await flushPromises()
		const sent = state.call.mock.lastCall?.[1].works
		expect(sent[2]).toMatchObject({ member: 'third', work_maximum: 56 })
		expect(sent[2].cells[0]).toEqual({ n: 1, marks: 1, maximum: 1 })
		expect(sent[3].cells).toHaveLength(1)
		expect(sent[5].member).toBe('first')
		w.unmount()
	})
	it('rejects unsupported files locally and stops polling after cancellation', async () => {
		vi.useFakeTimers()
		state.call.mockResolvedValue({ status: 'pending' })
		const hold = ref(false)
		const w = open(hold)
		expect(hold.value).toBe(true)
		await choose(w, 'other.exe')
		expect(w.get('[role=alert]').text()).toContain('формат')
		expect(state.upload).not.toHaveBeenCalled()
		await start(w)
		await w.get('footer button').trigger('click')
		expect(w.emitted('close')).toHaveLength(1)
		w.unmount()
		expect(hold.value).toBe(false)
		await vi.advanceTimersByTimeAsync(6000)
		expect(state.call).toHaveBeenCalledTimes(1)
	})
})
