/**
 * Drop-in: call createShareLink(reportId) from a "Share" button.
 * Expects API_BASE (e.g. '' or 'http://localhost:8000') and showToast(message, type) in your app.
 */
async function createShareLink(reportId) {
    try {
        const protect = window.confirm('Protect this share link with a password?');
        let password = '';
        if (protect) {
            password = window.prompt('Set share password (min 4 chars):', '') || '';
            if (password.length < 4) {
                showToast('Password must be at least 4 characters.', 'error');
                return;
            }
        }

        const res = await fetch(`${API_BASE}/api/share/create`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                report_id: reportId,
                password,
                expires_hours: 24 * 7,
            }),
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err?.detail || 'Failed to create share link');
        }
        const data = await res.json();
        const absoluteUrl = `${window.location.origin}${data.share_url}`;

        try {
            await navigator.clipboard.writeText(absoluteUrl);
            showToast('Share link copied to clipboard.', 'success');
        } catch {
            showToast(`Share link: ${absoluteUrl}`, 'info');
        }
    } catch (err) {
        showToast(err.message || 'Could not create share link', 'error');
    }
}
