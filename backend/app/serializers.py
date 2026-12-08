"""响应序列化：把 ORM 对象组装为前端需要的字典，权限相关字段在此收敛。"""
from sqlalchemy import select
from sqlalchemy.orm import Session
from . import models as m
from . import services as svc


def user_out(u: m.User) -> dict:
    return {
        "id": u.id, "username": u.username, "display_name": u.display_name,
        "is_platform_admin": u.is_platform_admin,
    }


def community_out(db: Session, c: m.Community, viewer_id: int) -> dict:
    ms = svc.get_membership(db, c.id, viewer_id)
    return {
        "id": c.id, "slug": c.slug, "name": c.name, "description": c.description,
        "rules": c.rules, "owner_id": c.owner_id, "is_private": c.is_private,
        "created_day": c.created_day,
        "my_membership": (
            {"status": ms.status, "role": ms.role,
             "applied_day": ms.applied_day, "decided_day": ms.decided_day,
             "decision_reason": ms.decision_reason}
            if ms else None
        ),
        "my_role": ms.role if ms and ms.status == m.MEMBERSHIP_APPROVED else (
            "owner" if c.owner_id == viewer_id else None
        ),
    }


def version_out(v: m.PostVersion) -> dict:
    return {
        "id": v.id, "version_no": v.version_no, "title": v.title, "body": v.body,
        "author_note": v.author_note, "supersedes_error": v.supersedes_error,
        "created_day": v.created_day,
    }


def review_item_out(db: Session, it: m.ReviewItem) -> dict:
    decider = db.get(m.User, it.decided_by_id) if it.decided_by_id else None
    version = db.get(m.PostVersion, it.version_id)
    return {
        "id": it.id, "share_id": it.share_id, "community_id": it.community_id,
        "version_id": it.version_id, "version_no": version.version_no,
        "status": it.status, "submitted_day": it.submitted_day,
        "decided_day": it.decided_day,
        "decided_by": user_out(decider) if decider else None,
        "reason": it.reason,
        "snapshot_title": it.snapshot_title,
        "snapshot_body": it.snapshot_body,
        "snapshot_matches_version": (
            it.snapshot_title == version.title and it.snapshot_body == version.body
        ),
    }


def share_summary(db: Session, sh: m.Share, viewer: m.User) -> dict:
    community = db.get(m.Community, sh.community_id)
    post = db.get(m.Post, sh.post_id)
    av = svc.approved_version(db, sh)
    pending = svc.latest_pending_item(db, sh)
    return {
        "share_id": sh.id, "community_id": community.id,
        "community_name": community.name, "community_is_private": community.is_private,
        "post_id": post.id, "status": sh.status, "status_day": sh.status_day,
        "status_note": sh.note,
        "own_approved_version_no": av.version_no if av else None,
        "current_commit_version_no": svc.current_commit_no(db, post),
        "pending_version_no": (
            db.get(m.PostVersion, pending.version_id).version_no if pending else None
        ),
        "can_view": svc.can_view_community(db, community, viewer.id),
    }


def post_out(db: Session, post: m.Post, viewer: m.User, day: int) -> dict:
    shares = db.scalars(select(m.Share).where(
        m.Share.post_id == post.id).order_by(m.Share.community_id)).all()
    latest = svc._latest_version(db, post.id)
    return {
        "id": post.id,
        "author": user_out(db.get(m.User, post.author_id)),
        "title": latest.title,
        "created_day": post.created_day,
        "source_status": post.source_status,
        "deleted_day": post.deleted_day,
        "delete_reason": post.delete_reason,
        "error_notice_active": post.error_notice_active,
        "error_notice_text": post.error_notice_text,
        "error_notice_day": post.error_notice_day,
        "fix_version_id": post.fix_version_id,
        "fix_version_no": (
            db.get(m.PostVersion, post.fix_version_id).version_no
            if post.fix_version_id else None
        ),
        "latest_version_no": latest.version_no,
        "current_commit_version_no": svc.current_commit_no(db, post),
        "is_mine": post.author_id == viewer.id,
        "versions": [version_out(v) for v in post.versions],
        "shares": [share_summary(db, sh, viewer) for sh in shares],
    }


def reply_out(db: Session, r: m.Reply, viewer: m.User,
              blocked_ids: set[int] | None = None, depth: int = 0) -> dict:
    if blocked_ids is None:
        blocked_ids = svc.blocked_user_ids(db, viewer.id)
    author = db.get(m.User, r.author_id)
    out = {
        "id": r.id, "share_id": r.share_id, "community_id": r.community_id,
        "parent_id": r.parent_reply_id, "depth": depth,
        "author": user_out(author),
        "body": r.body if r.status == m.REPLY_ACTIVE else None,
        "created_day": r.created_day, "status": r.status, "status_day": r.status_day,
        "reason": r.reason, "is_mine": r.author_id == viewer.id,
        "quote": svc.quote_view(db, r.quote, viewer, blocked_ids) if r.quote else None,
        # 阅读投影字段：node_kind=blocked_placeholder 表示服务端已按个人屏蔽移除正文
        "node_kind": "reply", "hidden": False, "placeholder_text": None,
    }
    if r.status == m.REPLY_ACTIVE and r.author_id in blocked_ids:
        name = author.display_name if author else f"用户#{r.author_id}"
        out.update({
            "node_kind": "blocked_placeholder",
            "body": None,
            # 被屏蔽节点自身携带的引用（可能含其转载文本）随节点整体占位，不下发
            "quote": None,
            "hidden": True,
            "placeholder_text": (
                f"你已屏蔽「{name}」：该回复正文及其引用已按你的个人屏蔽在服务端隐藏；"
                f"此节点保留在讨论树中的位置，其他人对它的合法回复仍照常显示。"),
        })
    return out


def reply_tree_out(db: Session, share: m.Share, viewer: m.User) -> list[dict]:
    """讨论树的服务端阅读投影：返回按 id 排序的扁平整树（含父边/深度/占位节点）。

    投影在服务端完成：被屏蔽作者的节点只含占位字段，其正文与引用快照不进入响应。
    """
    rows = db.scalars(select(m.Reply).where(
        m.Reply.share_id == share.id).order_by(m.Reply.id)).all()
    blocked = svc.blocked_user_ids(db, viewer.id)
    depths = svc.reply_tree_depths(list(rows))
    return [reply_out(db, r, viewer, blocked, depths.get(r.id, 0)) for r in rows]


def block_out(db: Session, b: m.UserBlock) -> dict:
    return {
        "id": b.id,
        "created_day": b.created_day,
        "blocked_user": user_out(db.get(m.User, b.blocked_user_id)),
    }


def report_out(db: Session, rp: m.Report, include_identity: bool) -> dict:
    data = {
        "id": rp.id, "community_id": rp.community_id,
        "target_type": rp.target_type, "target_id": rp.target_id,
        "reason": rp.reason, "detail": rp.detail, "created_day": rp.created_day,
        "status": rp.status, "handled_day": rp.handled_day, "mod_note": rp.mod_note,
    }
    if include_identity:
        data["reporter"] = user_out(db.get(m.User, rp.reporter_id))
        data["handled_by"] = (
            user_out(db.get(m.User, rp.handled_by_id)) if rp.handled_by_id else None
        )
    return data


def notification_out(n: m.Notification, availability: dict | None = None) -> dict:
    data = {
        "id": n.id, "type": n.type, "text": n.text,
        "community_id": n.community_id, "ref_type": n.ref_type, "ref_id": n.ref_id,
        "created_day": n.created_day, "is_read": n.is_read,
        # 个人投影：该通知所指内容当前是否可取、不可得原因、可跳转的分享
        "content_available": True, "unavailable_reason": None, "share_id": None,
    }
    if availability is not None:
        data["content_available"] = availability["available"]
        data["unavailable_reason"] = availability["reason"]
        data["share_id"] = availability.get("share_id")
    return data


def audit_out(db: Session, e: m.AuditEvent) -> dict:
    actor = db.get(m.User, e.actor_id) if e.actor_id else None
    return {
        "id": e.id, "day": e.day, "action": e.action,
        "actor": user_out(actor) if actor else None,
        "community_id": e.community_id, "post_id": e.post_id,
        "share_id": e.share_id, "details": e.details,
    }
