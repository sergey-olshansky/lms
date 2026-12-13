import { flushPromises, mount } from '@vue/test-utils'
import { call } from 'frappe-ui'
import { expect, it, vi } from 'vitest'
import HomeworkPhotos from '@/components/HomeworkPhotos.vue'
import ReviewNotes from '@/components/Assessment/ReviewNotes.vue'
import { reviewsByFile, solutionFiles } from '@/utils/solutionReview'

vi.mock('frappe-ui', () => ({
	call: vi.fn(),
	Button: { template: '<button><slot /></button>' },
	Dialog: { template: '<section><slot /><slot name="actions" /></section>' },
}))

const photo = {
	name: 'sheet',
	file_name: 'page.jpg',
	file_url: '/private/files/sheet.jpg',
}
const first = {
	name: 'one',
	ai_decision: 'accepted',
	number: 33,
	files: [photo],
	reason: 'Решение верно',
}

it('marks and explains each answer in order on the original gallery photo', async () => {
	const rows = [
		{
			...first,
			name: 'last',
			number: 35,
			ai_decision: 'rejected',
			reason: 'Ошибка в формуле',
		},
		{
			...first,
			name: 'two',
			number: 34,
			ai_decision: 'manual',
			reason: 'Проверьте вручную',
		},
		{ ...first, files: [photo, photo], marks: 0, overridden: true },
	]
	const reviews = reviewsByFile(rows)
	const wrapper = mount(HomeworkPhotos, {
		props: { scope: 'solution', rows: [photo], reviews },
		global: {
			directives: { safeHtml: {}, external: {} },
			mocks: { __: () => ({ format: () => 'Открыть' }) },
		},
	})
	expect(wrapper.findAll('img')).toHaveLength(1)
	const button = wrapper.get('[data-testid="solution-photo-sheet"]')
	expect(wrapper.text()).toBe('✓?−')
	expect(wrapper.get('button[title*="34"]').attributes('aria-label')).toContain(
		'Нужна проверка',
	)
	expect(button.attributes('aria-label')).toContain('№ 34')
	expect(wrapper.text()).not.toContain('Ошибка в формуле')
	await button.trigger('click')
	expect(wrapper.text()).toContain('Решение верно')
	expect(wrapper.text()).toContain('Ошибка в формуле')
	expect(wrapper.text()).toContain('Проверьте вручную')
	expect(wrapper.text().indexOf('Решение верно')).toBeLessThan(
		wrapper.text().indexOf('Ошибка в формуле'),
	)
	expect(wrapper.find('input').exists()).toBe(false)
	await wrapper.get('[data-testid="solution-photo-close"]').trigger('click')
	await wrapper.get('button[title*="34"]').trigger('click')
	expect(wrapper.findAll('[data-review-row]')).toHaveLength(1)
	expect(wrapper.text()).toContain('Проверьте вручную')
	expect(wrapper.text()).not.toContain('Решение верно')
	wrapper.unmount()
})

it('saves a partial score for just the opened question', async () => {
	const wrapper = mount(ReviewNotes, {
		props: {
			items: [
				{
					...first,
					submission: 'sub',
					ai_decision: 'manual',
					editable: true,
					total: 3,
				},
			],
		},
		global: { directives: { safeHtml: {} } },
	})
	await wrapper.get('button').trigger('click')
	await wrapper.get('input').setValue(2)
	await wrapper
		.findAll('button')
		.find((b) => b.text() === 'Сохранить')!
		.trigger('click')
	await flushPromises()
	expect(call).toHaveBeenCalledWith(
		expect.stringContaining('save_submission_grades'),
		{
			submission: 'sub',
			grades: [{ name: 'one', marks: 2 }],
		},
	)
	expect(wrapper.emitted('saved')).toHaveLength(1)
	wrapper.unmount()
})

it('marks a checked but unmatched sheet as uncertain and leaves unsubmitted photos alone', () => {
	expect(reviewsByFile([])[photo.name]).toBeUndefined()
	expect(reviewsByFile([], [photo])[photo.name][0].ai_decision).toBe('manual')
})

it('shows a shared homework sheet once, keeping different attachments with the same filename', () => {
	const other = { ...photo, name: 'other' }
	expect(solutionFiles([first, { files: [photo, other] }], [photo])).toEqual([
		photo,
		other,
	])
})

it('allows cancelling a changed mark without sending or losing the original grade', async () => {
	vi.mocked(call).mockClear()
	const wrapper = mount(ReviewNotes, {
		props: {
			inline: true,
			items: [
				{ ...first, submission: 'sub', editable: true, marks: 3, total: 3 },
			],
		},
		global: { directives: { safeHtml: {} } },
	})
	const input = wrapper.get('input')
	await input.setValue(5)
	expect(wrapper.text()).toContain('от 0 до 3')
	expect(wrapper.get('button').attributes('disabled')).toBeDefined()
	await input.setValue(0)
	expect(wrapper.get('button').attributes('disabled')).toBeUndefined()
	await input.trigger('keydown', { key: 'Escape' })
	expect(input.element.value).toBe('3')
	expect(wrapper.text()).not.toContain('Сохранить')
	expect(call).not.toHaveBeenCalled()
	wrapper.unmount()
})
