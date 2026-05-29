async function openShareModal(reportId) {
    const res = await fetch(`/api/blockchain/verify/${reportId}`);
    const data = await res.json();
    // Render verification badge and transaction link
}

async function loadSharedReport(reportId) {
    const res = await fetch(`/api/shared-data/${reportId}`);
    const data = await res.json();
    if (data.locked) {
        showSection('password');
        // Handle unlock button click
    } else {
        renderDashboard(data.report);
    }
}
