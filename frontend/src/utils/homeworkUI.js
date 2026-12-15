// Legacy responses may still carry both flags alongside the course tasks.
export function fileOnly(work) {
	return Boolean(work.require_solution && !Number(work.total_requirements) && !work.requirements?.length)
}

export function workProgress(work, attached = work.has_solution) {
	if (fileOnly(work)) return { completed: Number(Boolean(attached)), total: 1 }
	return {
		completed: Number(work.completed_requirements || 0),
		total: Number(work.total_requirements || 0),
	}
}

export function requirementDone(row) {
	return ['Completed', 'Completed Earlier'].includes(row.status)
}

export function pendingRequirement(row) {
	return row.requirement_type !== 'Reference' && !requirementDone(row) &&
		(!row.folder_empty || row.status === 'Unavailable')
}

export function homeworkStatus(status, revision = false) {
	if (revision) return __('Homework needs changes')
	return ({
		'To Do': __('Homework to do'),
		'In Progress': __('Homework in progress'),
		Review: __('Homework in review'),
		Done: __('Accepted homework'),
	})[status] || status
}

export function mayAccept(work) {
	return work && !work.cancelled && ['To Do', 'In Progress', 'Review'].includes(work.status)
}
