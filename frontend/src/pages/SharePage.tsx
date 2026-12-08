import { useState } from 'react'
import { useAsync, useAuth, useRouter, useToast, statusBadge, useBlocks } from '../state'
import { endpoints } from '../api'
import type { ShareView, Reply, Community } from '../types'

export default function SharePage({ shareId }: { shareId: number }) {
  const { user } = useAuth()
  const { go } = useRouter()
  const toast = useToast()
  const blocks = useBlocks()
  const view = useAsync<ShareView>(() => endpoints.share(shareId), [shareId, user?.id])
  const replies = useAsync<Reply[]>(() => endpoints.replies(shareId), [shareId, user?.id, blocks.blockedIds.size])
  const communities = useAsync<Community[]>(() => endpoints.communities(), [user?.id])
  const [body, setBody] = useState('')
  const [sourceReplyId, setSourceReplyId] = useState<number | undefined>(undefined)
  const [busy, setBusy] = useState(false)

  if (view.loading || !view.data) {
    if (view.error) return <div className="panel"><div className="notice danger">{view.error}</div></div>
    return <p className="muted">加载中…</p>
  }
  const s = view.data
  const c = communities.data?.find((x) => x.id === s.community_id)
  const isMod = c && (c.owner_id === user?.id || c.my_membership?.role === 'moderator')
  const isMember = c && (c.owner_id === user?.id || c.my_membership?.status === 'approved')

  const refreshProjection = async () => {
    replies.reload()
    view.reload()
  }

  const sendReply = async () => {
    if (!body.trim()) { toast('回复内容不能为空', 'err'); return }
    setBusy(true)
    try {
      await endpoints.createReply(shareId, body, sourceReplyId)
      setBody(''); setSourceReplyId(undefined)
      toast('回复已发布（仅本社区可见）')
      replies.reload()
    } catch (e) { toast((e as Error).message, 'err') } finally { setBusy(false) }
  }

  const report = async (targetType: 'share' | 'reply', targetId: number) => {
    const reason = window.prompt('举报原因（仅本社区版务可见）')
    if (!reason || !reason.trim()) return
    const detail = window.prompt('补充说明（可留空）') ?? undefined
    try {
      await endpoints.createReport(s.community_id, {
        target_type: targetType, target_id: targetId, reason, detail,
      })
      toast('举报已提交给本区版务')
    } catch (e) { toast((e as Error).message, 'err') }
  }

  const withdraw = async () => {
    if (!window.confirm('撤回后本社区将只保留受限占位与合法回复，其他社区不受影响。确认撤回？')) return
    try {
      await endpoints.withdrawShare(shareId)
      toast('已撤回本社区分享')
      view.reload()
    } catch (e) { toast((e as Error).message, 'err') }
  }

  const modRemove = async (r: Reply) => {
    const reason = window.prompt('版务移除理由（必填）')
    if (!reason || !reason.trim()) return
    try {
      await endpoints.modRemoveReply(r.id, reason)
      toast('已移除并通知作者')
      replies.reload()
    } catch (e) { toast((e as Error).message, 'err') }
  }

  const toggleBlock = async (userId: number, name: string, blockIt: boolean) => {
    try {
      if (blockIt) {
        await blocks.block(userId)
        toast(`已屏蔽「${name}」：其正文、引用原文与摘要已从你的视图按占位契约移除`)
      } else {
        await blocks.unblock(userId)
        toast(`已解除对「${name}」的屏蔽，可读范围按当前资格与帖子状态重建`)
      }
      await refreshProjection()
    } catch (e) { toast((e as Error).message, 'err') }
  }

  const saveEdit = async (r: Reply, newBody: string, newSource?: number) => {
    try {
      await endpoints.editReply(r.id, newBody, newSource)
      toast('回复已编辑（树位置与逻辑日不变，投影仍按你的屏蔽实时生效）')
      replies.reload()
    } catch (e) { toast((e as Error).message, 'err') }
  }

  const nodes = replies.data ?? []
  const activeVisible = nodes.filter((n) => n.status === 'active' && n.node_kind === 'reply').length
  const placeholderCount = nodes.filter((n) => n.node_kind === 'blocked_placeholder').length
  const postAuthorBlocked = s.display_mode === 'blocked_author' || s.post_author_blocked === true

  return (
    <div className="panel">
      <a onClick={() => go({ name: 'community', id: s.community_id })}>← 返回{ s.community_name }</a>
      <div className="row" style={{ marginTop: 8 }}>
        <h2 style={{ margin: 0 }}>{postAuthorBlocked ? '已屏蔽作者的主帖（正文已隐藏）' : (s.title ?? '受限内容')}</h2>
        <span className={`badge ${statusBadge(s.status).cls}`}>{statusBadge(s.status).text}</span>
        {s.community_is_private && <span className="badge purple">私密社区</span>}
        {postAuthorBlocked && <span className="badge gray">个人屏蔽投影</span>}
      </div>
      <p className="small-text muted">
        作者：{s.post.author.display_name}
        {blocks.isBlocked(s.author_id) && <span className="badge gray" style={{ marginLeft: 6 }}>你已屏蔽该作者</span>}
        {' · '}本区已批 v{s.own_approved_version ?? '无'} ·
        对外当前承诺 v{s.current_commit_version ?? '无'} ·
        待审 v{s.pending_version_no ?? '无'} · 逻辑日第 {s.day} 日
        {' '}<a onClick={() => go({ name: 'my-posts' })}>（查看共享稿来源与全部社区状态）</a>
      </p>

      {s.source_status === 'deleted' && (
        <div className="notice info">
          来源共享稿状态：作者已于第{s.deleted_day}日删除来源（{s.delete_reason}）。
          本区获准内容不会被静默删除，按规则保留并标注来源状态。
        </div>
      )}

      {s.display_mode === 'full' && (
        <div className="post-body">{s.body}</div>
      )}
      {s.display_mode === 'error_notice' && s.error_notice && (
        <div className="notice error-notice">
          <strong>待更正说明（第{s.error_notice.marked_day}日发布）</strong><br />
          {s.error_notice.text}
          <p className="small-text" style={{ marginBottom: 0 }}>
            旧版本 v{s.error_notice.shown_version_no} 已确认有误，立即停止作为现行指引；
            修复版 v{s.error_notice.fix_version_no} 尚待本社区/其他社区审批，
            审批完成前不展示旧文，也不自动猜测地址。
          </p>
        </div>
      )}
      {s.display_mode === 'readonly_snapshot' && (
        <>
          <div className="notice info">{s.placeholder}</div>
          <div className="post-body">{s.body}</div>
        </>
      )}
      {s.display_mode === 'hidden' && (
        <div className="notice info">{s.placeholder}</div>
      )}
      {s.display_mode === 'blocked_author' && (
        <div className="notice blocked-notice">
          <strong>🔇 个人屏蔽阅读投影（无正文占位契约）</strong>
          <p style={{ margin: '6px 0' }}>{s.blocked_author_placeholder}</p>
          <div className="row">
            <button className="small" onClick={() => void report('share', s.share_id)}>举报本帖</button>
            <button className="small" onClick={() => void toggleBlock(s.author_id, s.post.author.display_name, false)}>
              解除屏蔽该作者
            </button>
          </div>
        </div>
      )}

      <div className="row" style={{ marginTop: 12 }}>
        {s.post.is_mine && (s.status === 'active' || s.status === 'pending') && (
          <button className="warn small" onClick={() => void withdraw()}>撤回本人在本区的分享</button>
        )}
        {isMember && !postAuthorBlocked && (
          <button className="small" onClick={() => void report('share', s.share_id)}>举报本帖</button>
        )}
        {!s.post.is_mine && !blocks.isBlocked(s.author_id) && (
          <button className="small" onClick={() => {
            if (window.confirm(`屏蔽帖作者「${s.post.author.display_name}」？其主帖与回复正文将只对你按占位投影隐藏，不影响其社区资格，也不会通知对方。`)) {
              void toggleBlock(s.author_id, s.post.author.display_name, true)
            }
          }}>屏蔽帖作者</button>
        )}
      </div>

      {/* 分区讨论树：服务端已按当前读者投影，前端只负责按 depth 缩进渲染 */}
      <h3>
        本区讨论树（可见正文 {activeVisible} 条{placeholderCount > 0 ? ` · 屏蔽占位 ${placeholderCount} 个` : ''} ·
        仅限本区成员可见）
      </h3>
      <div className="projection-legend small-text muted">
        阅读契约：无正文占位——被屏蔽成员的节点保留位置但不含正文/引用原文；其分支下其他人的合法回复照常显示。
      </div>
      {nodes.map((r) => (
        <ReplyNode key={r.id} r={r} isMod={!!isMod} canReply={!!isMember}
          onQuote={() => { setSourceReplyId(r.id); toast('已选择引用本条回复，在下方填写你的回复') }}
          onReport={() => void report('reply', r.id)}
          onWithdraw={() => endpoints.withdrawReply(r.id).then(() => { toast('回复已撤回'); replies.reload() })
            .catch((e) => toast((e as Error).message, 'err'))}
          onModRemove={() => void modRemove(r)}
          onEdit={(nb, ns) => void saveEdit(r, nb, ns)}
          onToggleBlock={(blockIt) => void toggleBlock(r.author.id, r.author.display_name, blockIt)} />
      ))}
      {nodes.length === 0 && <p className="muted">本区还没有回复。</p>}

      {isMember ? (
        <div style={{ marginTop: 16 }}>
          <label>发表本区回复</label>
          <textarea value={body} onChange={(e) => setBody(e.target.value)}
            placeholder="回复只在本社区可见，不能把其他社区的私下回复搬到本区；引用被你屏蔽的成员时，引用原文也不会发给你" />
          {sourceReplyId && (
            <p className="small-text">
              正在引用/回复树节点 #{sourceReplyId}（同区引用同时构成讨论树父边）
              <a style={{ marginLeft: 8 }} onClick={() => setSourceReplyId(undefined)}>取消引用</a>
            </p>
          )}
          <label>或填写引用来源回复 ID（你必须当前具备来源社区权限，否则后端拒绝）</label>
          <input style={{ maxWidth: 320 }} placeholder="例如 5"
            value={sourceReplyId ?? ''}
            onChange={(e) => setSourceReplyId(e.target.value ? Number(e.target.value) : undefined)} />
          <div style={{ marginTop: 8 }}>
            <button className="primary" disabled={busy} onClick={() => void sendReply()}>
              {busy ? '发布中…' : '发布回复'}
            </button>
          </div>
        </div>
      ) : (
        <div className="notice info">你当前不是本社区成员，不能参与本区讨论。</div>
      )}
    </div>
  )
}

function ReplyNode({ r, isMod, canReply, onQuote, onReport, onWithdraw, onModRemove, onEdit, onToggleBlock }: {
  r: Reply; isMod: boolean; canReply: boolean
  onQuote: () => void; onReport: () => void; onWithdraw: () => void
  onModRemove: () => void
  onEdit: (body: string, sourceReplyId?: number) => void
  onToggleBlock: (blockIt: boolean) => void
}) {
  const blocks = useBlocks()
  const [editing, setEditing] = useState(false)
  const [editBody, setEditBody] = useState(r.body ?? '')
  const [editSource, setEditSource] = useState<string>(r.quote ? String(r.quote.source_reply_id) : '')

  // 个人屏蔽占位节点：无正文、无引用，保留树位置与举报/解除通道
  if (r.node_kind === 'blocked_placeholder') {
    return (
      <div className="reply blocked-placeholder" style={{ marginLeft: Math.min(r.depth * 22, 132) }}>
        <div className="row">
          <span className="block-lock">🔇</span>
          <strong className="muted">{r.author.display_name}</strong>
          <span className="muted small-text">第{r.created_day}日 · 回复 #{r.id}</span>
          <span className="badge gray">已屏蔽·无正文占位</span>
        </div>
        <p className="small-text muted" style={{ margin: '6px 0' }}>{r.placeholder_text}</p>
        <div className="row" style={{ marginTop: 4 }}>
          {canReply && <button className="small" onClick={onReport}>举报该回复</button>}
          <button className="small" onClick={() => onToggleBlock(false)}>解除屏蔽此人</button>
        </div>
      </div>
    )
  }

  if (r.status !== 'active') {
    return (
      <div className="reply" style={{ opacity: 0.75, marginLeft: Math.min(r.depth * 22, 132) }}>
        <span className={`badge ${statusBadge(r.status).cls}`}>
          {r.status === 'withdrawn' ? `作者于第${r.status_day}日撤回` : `版务于第${r.status_day}日移除`}
        </span>
        {r.status === 'removed' && <span className="small-text muted"> 理由：{r.reason}</span>}
        <span className="muted small-text"> · {r.author.display_name} · 第{r.created_day}日</span>
        {r.quote && <QuoteBlock r={r} />}
        <div className="row" style={{ marginTop: 6 }}>
          {canReply && <button className="small" onClick={onReport}>举报</button>}
        </div>
      </div>
    )
  }

  if (editing) {
    return (
      <div className="reply editing" style={{ marginLeft: Math.min(r.depth * 22, 132) }}>
        <div className="row">
          <strong>{r.author.display_name}</strong>
          <span className="muted small-text">编辑回复 #{r.id}（树位置与逻辑日不变）</span>
        </div>
        <textarea value={editBody} onChange={(e) => setEditBody(e.target.value)} />
        <label>改挂引用来源回复 ID（留空则保持原引用不变；填新 ID 会重新冻结引用快照）</label>
        <input style={{ maxWidth: 320 }} value={editSource} onChange={(e) => setEditSource(e.target.value)}
          placeholder={r.quote ? `当前引用 #${r.quote.source_reply_id}` : '无引用'} />
        <div className="row" style={{ marginTop: 8 }}>
          <button className="primary small" onClick={() => {
            if (!editBody.trim()) return
            onEdit(editBody, editSource.trim() ? Number(editSource) : undefined)
            setEditing(false)
          }}>保存编辑</button>
          <button className="small" onClick={() => { setEditing(false); setEditBody(r.body ?? '') }}>取消</button>
        </div>
      </div>
    )
  }

  return (
    <div className="reply" style={{ marginLeft: Math.min(r.depth * 22, 132) }}>
      {r.quote && <QuoteBlock r={r} />}
      <div className="row">
        <strong>{r.author.display_name}</strong>
        <span className="muted small-text">第{r.created_day}日 · #{r.id}{r.parent_id ? ` · 回复 #${r.parent_id}` : ' · 回主帖'}</span>
        {blocks.isBlocked(r.author.id) && <span className="badge gray">已屏蔽</span>}
      </div>
      <div style={{ whiteSpace: 'pre-wrap' }}>{r.body}</div>
      <div className="row" style={{ marginTop: 6 }}>
        {canReply && <button className="small" onClick={onQuote}>引用/回复本条</button>}
        {canReply && <button className="small" onClick={onReport}>举报</button>}
        {r.is_mine && <button className="small" onClick={() => { setEditing(true); setEditBody(r.body ?? '') }}>编辑</button>}
        {r.is_mine && <button className="small warn" onClick={onWithdraw}>本人撤回</button>}
        {isMod && !r.is_mine && <button className="small danger" onClick={onModRemove}>版务移除</button>}
        {!r.is_mine && !blocks.isBlocked(r.author.id) && (
          <button className="small" onClick={() => {
            if (window.confirm(`屏蔽「${r.author.display_name}」？其正文与引用原文将只对你隐藏，不影响其资格，也不会通知对方。`)) {
              onToggleBlock(true)
            }
          }}>屏蔽此人</button>
        )}
      </div>
    </div>
  )
}

function QuoteBlock({ r }: { r: Reply }) {
  const q = r.quote!
  // 个人屏蔽导致的引用占位：不可展开，不提供任何原文或系统拼补
  if (q.blocked_by_viewer) {
    return (
      <div className="quote-box quote-blocked">
        <div className="small-text muted">
          引用自「{q.source_community_name ?? '?'}」的回复 #{q.source_reply_id}
          {q.source_community_is_private ? '（私密社区）' : ''}
        </div>
        <div className="muted small-text">🔇 {q.hint ?? '引用来源来自你已屏蔽的成员，原文已隐藏。'}</div>
      </div>
    )
  }
  return (
    <div className="quote-box">
      <div className="small-text muted">
        引用自「{q.source_community_name}」{q.source_community_is_private ? '（私密社区）' : ''} 的回复 #{q.source_reply_id}
      </div>
      {q.has_access ? (
        q.body ? <div>“{q.body}”</div> : <div className="muted small-text">{q.hint}</div>
      ) : (
        <div className="muted small-text">🔒 {q.hint}</div>
      )}
    </div>
  )
}
