/**
 * 旅行社旅游管理系统 - 公共JavaScript
 */

// ============================================================
// 导航栏用户状态
// ============================================================
async function checkLogin() {
    try {
        const res = await fetch('/api/user/info');
        const data = await res.json();
        if (data.code === 200) {
            return data.data;
        }
    } catch (e) {}
    return null;
}

async function initNavUser() {
    const navUser = document.getElementById('navUser');
    if (!navUser) return;

    try {
        const res = await fetch('/api/user/info');
        const data = await res.json();
        if (data.code === 200) {
            const user = data.data;
            navUser.innerHTML = `
                <span class="user-name"><i class="fas fa-user-circle"></i> ${escapeHtml(user.real_name || user.username)}</span>
                <a href="/profile" class="btn btn-sm btn-secondary"><i class="fas fa-user"></i> 个人中心</a>
                <a href="/orders" class="btn btn-sm btn-secondary"><i class="fas fa-receipt"></i> 我的订单</a>
                ${user.role === 'ADMIN' ? '<a href="/admin" class="btn btn-sm btn-warning"><i class="fas fa-cog"></i> 管理后台</a>' : ''}
                <button class="btn btn-sm btn-info" onclick="showChangePassword()"><i class="fas fa-key"></i> 改密</button>
                <button class="btn btn-sm btn-danger" onclick="logout()"><i class="fas fa-sign-out-alt"></i> 退出</button>
            `;
        } else {
            navUser.innerHTML = `
                <a href="/login" class="btn btn-sm btn-primary"><i class="fas fa-sign-in-alt"></i> 登录</a>
                <a href="/register" class="btn btn-sm btn-secondary"><i class="fas fa-user-plus"></i> 注册</a>
            `;
        }
    } catch (e) {
        navUser.innerHTML = `
            <a href="/login" class="btn btn-sm btn-primary"><i class="fas fa-sign-in-alt"></i> 登录</a>
            <a href="/register" class="btn btn-sm btn-secondary"><i class="fas fa-user-plus"></i> 注册</a>
        `;
    }
}

async function logout() {
    try {
        await fetch('/api/logout', { method: 'POST' });
        showToast('已退出登录', 'success');
        setTimeout(() => location.reload(), 500);
    } catch (e) {
        showToast('退出失败', 'error');
    }
}

function showChangePassword() {
    showModal(`
        <h3>修改密码</h3>
        <form id="changePwdForm">
            <div class="form-group">
                <label>旧密码</label>
                <input type="password" id="oldPwd" required>
            </div>
            <div class="form-group">
                <label>新密码</label>
                <input type="password" id="newPwd" required minlength="6">
            </div>
            <div class="form-group">
                <label>确认新密码</label>
                <input type="password" id="confirmPwd" required minlength="6">
            </div>
            <div class="modal-actions">
                <button type="button" class="btn btn-secondary" onclick="hideModal()">取消</button>
                <button type="submit" class="btn btn-primary">确认修改</button>
            </div>
        </form>
    `);
    document.getElementById('changePwdForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        const old_password = document.getElementById('oldPwd').value;
        const new_password = document.getElementById('newPwd').value;
        const confirm = document.getElementById('confirmPwd').value;
        if (new_password !== confirm) {
            showToast('两次新密码输入不一致', 'warning');
            return;
        }
        if (new_password.length < 6) {
            showToast('新密码长度不能少于6位', 'warning');
            return;
        }
        try {
            const res = await fetch('/api/user/change-password', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ old_password, new_password })
            });
            const data = await res.json();
            if (data.code === 200) {
                hideModal();
                showToast('密码修改成功，请重新登录', 'success');
                setTimeout(() => { logout(); }, 1500);
            } else {
                showToast(data.msg, 'error');
            }
        } catch (e) {
            showToast('修改失败', 'error');
        }
    });
}

// ============================================================
// 移动端菜单
// ============================================================
function initNavToggle() {
    const toggle = document.getElementById('navToggle');
    const menu = document.querySelector('.nav-menu');
    const user = document.querySelector('.nav-user');
    if (toggle) {
        toggle.addEventListener('click', () => {
            menu.classList.toggle('show');
            user.classList.toggle('show');
        });
    }
}

// ============================================================
// Toast 通知
// ============================================================
function showToast(message, type = 'info') {
    const container = document.getElementById('toastContainer');
    if (!container) return;

    const icons = {
        success: 'fas fa-check-circle',
        error: 'fas fa-times-circle',
        warning: 'fas fa-exclamation-triangle',
        info: 'fas fa-info-circle'
    };

    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.innerHTML = `<i class="${icons[type] || icons.info}"></i><span>${message}</span>`;
    container.appendChild(toast);

    // 触发动画
    requestAnimationFrame(() => toast.classList.add('show'));

    setTimeout(() => {
        toast.classList.remove('show');
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}

// ============================================================
// 模态框
// ============================================================
function showModal(html) {
    const overlay = document.getElementById('modalOverlay');
    const content = document.getElementById('modalContent');
    if (overlay && content) {
        content.innerHTML = html;
        overlay.style.display = 'flex';
        requestAnimationFrame(() => overlay.classList.add('show'));
    }
}

function hideModal() {
    const overlay = document.getElementById('modalOverlay');
    const content = document.getElementById('modalContent');
    if (overlay) {
        overlay.classList.remove('show');
        setTimeout(() => {
            overlay.style.display = 'none';
            if (content) content.innerHTML = '';
        }, 300);
    }
}

// 点击遮罩关闭
document.addEventListener('click', (e) => {
    if (e.target.id === 'modalOverlay') {
        hideModal();
    }
});

// ============================================================
// 工具函数
// ============================================================

// HTML转义，防止XSS
function escapeHtml(str) {
    if (!str) return '';
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

function openLightbox(src) {
    const overlay = document.createElement('div');
    overlay.className = 'lightbox-overlay';
    overlay.onclick = () => overlay.remove();
    const img = document.createElement('img');
    img.src = src;
    overlay.appendChild(img);
    document.body.appendChild(overlay);
}

async function loadGalleryHtml(refType, refId) {
    try {
        const res = await fetch(`/api/images/${refType}/${refId}`);
        const data = await res.json();
        if (data.code === 200 && data.data.length > 0) {
            return `
                <div class="detail-gallery">
                    <h3><i class="fas fa-images"></i> 图片浏览 (${data.data.length})</h3>
                    <div class="detail-gallery-grid">
                        ${data.data.map(img => `
                            <div class="detail-gallery-item" onclick="openLightbox('${img.image_url}')">
                                <img src="${img.image_url}" onerror="this.parentElement.style.display='none'">
                            </div>
                        `).join('')}
                    </div>
                </div>
            `;
        }
    } catch (e) { console.error(e); }
    return '';
}

// 生成星级HTML
function getStars(rating) {
    if (!rating) return '';
    const full = Math.floor(rating);
    const half = rating % 1 >= 0.5 ? 1 : 0;
    const empty = 5 - full - half;
    let html = '';
    for (let i = 0; i < full; i++) html += '<i class="fas fa-star"></i>';
    if (half) html += '<i class="fas fa-star-half-alt"></i>';
    for (let i = 0; i < empty; i++) html += '<i class="far fa-star"></i>';
    return html;
}

// 格式化日期
function formatDate(dateStr) {
    if (!dateStr) return '-';
    const d = new Date(dateStr);
    if (isNaN(d.getTime())) return dateStr;
    return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
}

// 格式化日期时间
function formatDateTime(dateStr) {
    if (!dateStr) return '-';
    const d = new Date(dateStr);
    if (isNaN(d.getTime())) return dateStr;
    return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')} ${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`;
}

// ============================================================
// 初始化
// ============================================================
document.addEventListener('DOMContentLoaded', () => {
    initNavUser();
    initNavToggle();
});
