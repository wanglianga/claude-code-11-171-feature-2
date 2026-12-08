import { useAsync, useAuth, useRouter, useToast } from '../state'
import { endpoints } from '../api'
import type { Notification } from '../types'

export default function NotificationsPage() {
  const { user } = useAuth()
  const { go } = useRouter()
  const toast = useToast()
  const { data, loading, reload } = useAsync(() => endpoints.notifications(), [user?.id])
  const summary = useAsync(() => endpoints.unreadSummary(), [user?.id])

  const open = async (n: Notification) => {
    if (!n.content_available) {
      toast(n.unavailable_reason ?? '该通知所指内容当前不可见', 'err')
      return
    }
    if (!n.is_read) {
      try { await endpoints.markRead(n.id); reload(); summary.reload() } catch (e) { toast((e as Error).message, 'err') }
    }
    // 回复提醒带服务端投影出的 share_id；分享/举报类按 ref 类型跳转
    if (n.ref_type === 'reply' && n.share_id) go({ name: 'share', id: n.share_id })
    else if (n.ref_type === 'share' && n.ref_id) go({ name: 'share', id: n.ref_id })
  }

  if (loading) return <p className="muted">加载中…</p>
  const notes = data ?? []
  const s = summary.data
  const visibleUnread = s?.unread_visible ?? notes.filter((n) => !n.is_read && n.content_available !== false).length
  const hiddenUnread = (s?.unread_hidden_blocked ?? 0) + (s?.unread_hidden_access ?? 0) + (s?.unread_hidden_gone ?? 0)

  return (
    <div className="panel">
      <div className="row">
        <h2 style={{ margin: 0 }}>我的通知</h2>
        <span className="badge amber">{visibleUnread} 条可取未读</span>
        {hiddenUnread > 0 && <span className="badge gray" title={s?.reason ?? ''}>{hiddenUnread} 条按投影不可开</span>}
        <span className="spacer" />
        <button className="small" onClick={() => endpoints.markAllRead().then(() => {
          toast('已全部标读'); reload(); summary.reload()
        })}>
          全部标读
        </button>
      </div>

      <div className="notice info">
        通知按人隔离，只可能来自你有权限的社区或你本人的内容；举报与跨区讨论不会通过通知泄露给无权限成员。
        个人屏蔽后不再生成来自被屏蔽成员的<strong>新回复提醒</strong>；屏蔽前的历史提醒保留，但所指正文当前不可得时会明确标注原因。
      </div>
      {s?.reason && <div className="notice blocked-notice">📭 {s.reason}</div>}

      {notes.map((n) => {
        const blocked = n.content_available === false
        return (
          <div key={n.id} className="card" style={{ background: n.is_read ? '#fff' : '#f7fbfa', opacity: blocked ? 0.82 : 1 }}>
            <div className="row">
              {!n.is_read && !blocked && <span className="unread-dot" />}
              <span className="badge gray">{n.type}</span>
              <span className="muted small-text">第{n.created_day}日</span>
              {blocked && <span className="badge gray">内容当前不可见</span>}
            </div>
            <p style={{ margin: '6px 0' }}>{n.text}</p>
            {blocked && (
              <p className="small-text" style={{ color: 'var(--warn)', margin: '4px 0' }}>🔇 {n.unavailable_reason}</p>
            )}
            <div className="row">
              {!blocked && ((n.ref_type === 'share' && n.ref_id) || (n.ref_type === 'reply' && n.share_id)) && (
                <button className="small" onClick={() => void open(n)}>打开相关分区帖</button>
              )}
              {!n.is_read && (
                <button className="small" onClick={() => endpoints.markRead(n.id).then(() => { reload(); summary.reload() })
                  .catch((e) => toast((e as Error).message, 'err'))}>标为已读</button>
              )}
            </div>
          </div>
        )
      })}
      {notes.length === 0 && <p className="muted">暂无通知。</p>}
    </div>
  )
}
