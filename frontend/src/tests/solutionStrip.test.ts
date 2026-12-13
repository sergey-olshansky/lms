import { flushPromises, mount } from '@vue/test-utils'
import { call } from 'frappe-ui'
import { expect, it, vi } from 'vitest'
import SolutionStrip from '@/components/Assessment/SolutionStrip.vue'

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
	status: 'accepted',
	number: 33,
	files: [photo],
	reason: 'Решение верно',
}

it('opens both explanations on a shared sheet without navigation or duplicate photos', async () => {
	const wrapper = mount(SolutionStrip, {
		props: {
			items: [
				first,
				{
					...first,
					name: 'two',
					number: 34,
					status: 'rejected',
					reason: 'Ошибка в формуле',
				},
			],
		},
		global: { directives: { safeHtml: {} } },
	})
	expect(wrapper.findAll('img')).toHaveLength(1)
	expect(wrapper.text()).toContain('№ 33, 34')
	expect(wrapper.text()).not.toContain('Ошибка в формуле')
	await wrapper.get('button').trigger('click')
	expect(wrapper.text()).toContain('Решение верно')
	expect(wrapper.text()).toContain('Ошибка в формуле')
	expect(wrapper.find('input').exists()).toBe(false)
	wrapper.unmount()
})

it('saves a partial score for just the opened question', async () => {
	const wrapper = mount(SolutionStrip, {
		props: {
			submission: 'sub',
			items: [{ ...first, status: 'manual', editable: true, total: 3 }],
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
