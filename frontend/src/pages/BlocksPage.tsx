import { useState } from 'react'
import { useAsync, useToast, useBlocks } from '../state'
import { endpoints } from '../api'
import type { BlockList } from '../types'

// 个人屏蔽管理：名单只有本人可见；屏蔽只影响本人新请求的阅读投影与提醒
export default function BlocksPage() {
  const toast = useToast()
  const blocksCtx = useBlocks()
  const { data, loading, reload } = useAsync<BlockList>(() => endpoints.blocks(), [])
  const [userIdInput, setUserIdInput] = useState('')
  const [busyId, setBusyId] = useState<number | null>(null)

  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn()
      toast(ok)
      await blocksCtx.refresh()
      reload()
    } catch (e) {
      toast((e as Error).message, 'err')
    }
  }

  const blockById = async () => {
    const id = Number(userIdInput.trim())
    if (!Number.isInteger(id) || id <= 0) { toast('请输入有效的用户 ID（数字）', 'err'); return }
    setBusyId(id)
    try {
      await blocksCtx.block(id)
      toast('已屏蔽：该成员的正文、引用原文与搜索摘要将从你的视图中移除（占位契约）')
      setUserIdInput('')
      reload()
    } catch (e) {
      toast((e as Error).message, 'err')
    } finally {
      setBusyId(null)
    }
  }

  const unblock = async (userId: number, name: string) => {
    setBusyId(userId)
    await act(async () => { await blocksCtx.unblock(userId) },
      `已解除对「${name}」的屏蔽，可读范围按当前资格与帖子状态重建`)
    setBusyId(null)
  }

  const list = data?.blocks ?? []

  return (
    <div className="panel">
      <h2>个人屏蔽与讨论阅读投影</h2>
      <div className="notice info">
        本系统采用 <strong>无正文占位契约（placeholder）</strong>，并贯穿讨论树、主题帖、搜索、引用、提醒与未读数：
        <ul className="checklist" style={{ margin: '6px 0 0' }}>
          <li>屏蔽由你本人确认，只影响<strong>你自己</strong>的新请求；不删除任何人的帖子或回复。</li>
          <li>被屏蔽者的节点保留为<strong>无正文占位</strong>，树位置与回复关系不丢；其下方其他人（如 C/E）的合法解释仍可读。</li>
          <li>被屏蔽者写在引用里的旧文，对你输出为<strong>不可展开占位</strong>；搜索摘要、新回复提醒同样不再下发其正文。</li>
          <li>屏蔽关系<strong>不向被屏蔽者或任何版务视图公开</strong>；解除屏蔽不会通知对方，也不恢复已被社区正式下架的内容。</li>
          <li>版务处理仍按岗位授权查看必要原文、办结未办举报；你的个人屏蔽不能让审核责任消失。</li>
        </ul>
      </div>

      <h3>按用户 ID 屏蔽</h3>
      <div className="row">
        <input style={{ maxWidth: 220 }} placeholder="用户 ID，例如 7（可在成员列表或回复作者处屏蔽）"
          value={userIdInput} onChange={(e) => setUserIdInput(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && void blockById()} />
        <button className="primary" disabled={busyId !== null} onClick={() => void blockById()}>
          {busyId !== null ? '处理中…' : '屏蔽该用户'}
        </button>
      </div>

      <h3>我的屏蔽名单（{list.length}）</h3>
      {loading ? <p className="muted">加载中…</p> : null}
      {!loading && list.length === 0 && (
        <p className="muted">你还没有屏蔽任何成员。可在帖子讨论的回复作者行、社区成员表中点击“屏蔽此人”。</p>
      )}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {list.map((b) => (
          <div key={b.id} className="card row" style={{ justifyContent: 'space-between' }}>
            <div>
              <strong>{b.blocked_user.display_name}</strong>
              <span className="muted small-text">
                {' '}@ {b.blocked_user.username} · 用户 ID {b.blocked_user.id} · 第{b.created_day}日屏蔽
              </span>
              {blocksCtx.isBlocked(b.blocked_user.id) && (
                <span className="badge gray" style={{ marginLeft: 8 }}>投影生效中</span>
              )}
            </div>
            <button className="small" disabled={busyId === b.blocked_user.id}
              onClick={() => void unblock(b.blocked_user.id, b.blocked_user.display_name)}>
              解除屏蔽
            </button>
          </div>
        ))}
      </div>

      <div className="notice" style={{ marginTop: 16 }}>
        解除屏蔽后，系统按你当前的社区成员资格与内容治理状态实时重建可读范围：
        社区已下架/作者撤回的内容不会因解除而恢复；屏蔽期间的旧提醒不会被伪造成“刚发生”，
        也不会向被屏蔽者发送任何通知。
      </div>
    </div>
  )
}
