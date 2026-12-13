import { flushPromises, mount } from '@vue/test-utils'
import { call } from 'frappe-ui'
import { expect, it, vi } from 'vitest'
import GraderPanel from '@/components/Assessment/GraderPanel.vue'

vi.mock('frappe-ui', () => ({ call: vi.fn() }))

it('requires a choice for multiple attempts and starts a single homework batch', async () => {
	const panel = {
		enabled: true, occupied: 2, items: [], report: {},
		choices: [
			{ quiz: 'one', name: 'A', title: 'Арены' },
			{ quiz: 'one', name: 'B', title: 'Арены' },
			{ quiz: 'two', name: 'C', title: 'Алканы' },
		],
	}
	vi.mocked(call).mockResolvedValue(panel)
	const wrapper = mount(GraderPanel, { props: { assignment: 'work' } })
	await flushPromises()
	expect(wrapper.text()).toContain('занято 2 из 10')
	expect(wrapper.findAll('select').map(el => el.element.value)).toEqual(['', 'C'])
	await wrapper.get('select').setValue('B')
	vi.mocked(call).mockResolvedValueOnce({ started: 2 })
	await wrapper.get('button').trigger('click')
	await flushPromises()
	expect(call).toHaveBeenCalledWith('lms.lms.quiz_ai.runs.start', { assignment: 'work', attempts: ['B','C'] })
	expect(wrapper.text()).toContain('Добавлено в очередь · 2')
	wrapper.unmount()
})

it('shows the scoped queue and disables duplication of a running test', async () => {
	vi.mocked(call).mockResolvedValue({
		enabled: true, occupied: 10, report: {},
		items: [{ submission: 'A', student: 'Ученица', title: 'Арены', stage: 'queued', position: 3 }],
		choices: [{ quiz: 'one', name: 'A', busy: true }],
	})
	const wrapper = mount(GraderPanel, {
		props: { submission: 'A' },
		global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } },
	})
	await flushPromises()
	const [start, queue] = wrapper.findAll('button')
	expect(start.element.disabled).toBe(true)
	await queue.trigger('click')
	await flushPromises()
	expect(wrapper.text()).toContain('место 3')
	wrapper.unmount()
})
