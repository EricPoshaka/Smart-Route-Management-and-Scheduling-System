// Dashboard Page - ERIC
async function renderDashboard(title, container) {
    title.innerText = "Home";
    const stats = await apiGet(`/stats`);
    const operations = await apiGet(`/operations/today`);
    
    if(!stats) { container.innerHTML = "<div class='panel'>Error loading stats.</div>"; return; }

    const banner = `
        <div class="welcome-banner">
            <div>
                <h1>Welcome, ${currentUser.username}!</h1>
                <p>Role: ${currentUser.role} | Smart Road Transport Depot System</p>
            </div>
            <div class="live-clock">
                <div class="time" id="dash-time">--:--:--</div>
                <div class="date" id="dash-date">Loading date...</div>
            </div>
        </div>
    `;

    setInterval(() => {
        const now = new Date();
        const timeStr = now.toLocaleTimeString();
        const dateStr = now.toLocaleDateString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' });
        const tEl = document.getElementById('dash-time');
        const dEl = document.getElementById('dash-date');
        if(tEl) tEl.innerText = timeStr;
        if(dEl) dEl.innerText = dateStr;
    }, 1000);

    const tripList = (operations || []).slice(0, 5).map(op => {
        const isDelayed = op.status === 'Delayed';
        const isComplete = op.status === 'Completed';
        const badgeClass = isDelayed ? 'badge-red' : (isComplete ? 'badge-purple' : 'badge-green');
        return `
            <div class="trip-list-item">
                <div>
                    <div class="route">${op.route_name}</div>
                    <div class="info">${op.registration_no} • ${op.driver_name}</div>
                </div>
                <div style="text-align:right">
                    <div style="font-weight:600;">${op.departure_time.substring(11, 16)}</div>
                    <span class="badge ${badgeClass}">${op.status}</span>
                </div>
            </div>
        `;
    }).join('');

    container.innerHTML = banner + `
        <div class="grid-3">
            <div class="stat-card"><h4>Total Vehicles</h4><div class="value">${stats.vehicles}</div></div>
            <div class="stat-card"><h4>Active Drivers</h4><div class="value">${stats.drivers}</div></div>
            <div class="stat-card"><h4>Scheduled Trips</h4><div class="value">${stats.trips}</div></div>
        </div>
        
        <div class="grid-2">
            <div class="panel">
                <h3>Today's Schedule <span style="font-size:12px; opacity:0.7; font-weight:400;">(Next 5)</span></h3>
                ${tripList || '<p style="padding:10px; opacity:0.7;">No trips scheduled for today.</p>'}
            </div>
            <div class="panel">
                <h3>Quick Actions</h3>
                <div style="display:flex; gap:10px; flex-wrap:wrap;">
                    ${(currentUser.role === 'Administrator' || currentUser.role === 'Supervisor') ? `<button class="btn btn-secondary" onclick="loadPage('routes')">Route Planning</button>` : ''}
                    ${currentUser.role === 'Administrator' ? `<button class="btn btn-warning" onclick="loadPage('users')">Manage Users</button>` : ''}
                </div>
            </div>
        </div>
    `;
}
