"""个人屏蔽管理路由：屏蔽关系只有本人可见、只影响本人新请求的投影。

主接口为 REST 风格 /api/blocks/{user_id}；同时提供与本仓库动作式路由一致的
别名（POST /api/blocks 带 user_id、POST /api/users/{user_id}/block|unblock），
所有入口调用同一服务规则，行为与隐私边界完全一致。
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from .. import models as m
from .. import services as svc
from .. import schemas as sc
from ..serializers import block_out

router = APIRouter()


@router.get("/blocks")
def list_blocks(db: Session = Depends(get_db),
                user: m.User = Depends(get_current_user)):
    """我的屏蔽名单 + 本系统唯一阅读契约标识。"""
    rows = svc.list_user_blocks(db, user)
    return {
        "projection_contract": svc.READING_CONTRACT,
        "blocks": [block_out(db, b) for b in rows],
    }


def _do_block(db: Session, user: m.User, user_id: int) -> dict:
    try:
        row = svc.block_user(db, user, user_id, svc.current_day(db))
        db.commit()
    except svc.DomainError as e:
        raise HTTPException(status_code=e.status, detail=e.message)
    return block_out(db, row)


def _do_unblock(db: Session, user: m.User, user_id: int) -> dict:
    svc.unblock_user(db, user, user_id)
    db.commit()
    # 刻意不向被屏蔽者发送任何“你已被解除屏蔽”的通知
    return {"ok": True, "blocked_user_id": user_id}


@router.post("/blocks/{user_id}")
def block_user(user_id: int, db: Session = Depends(get_db),
               user: m.User = Depends(get_current_user)):
    return _do_block(db, user, user_id)


@router.post("/blocks", status_code=200)
def block_user_by_body(payload: sc.BlockUserIn, db: Session = Depends(get_db),
                       user: m.User = Depends(get_current_user)):
    return _do_block(db, user, payload.user_id)


@router.post("/blocks/{user_id}/unblock")
def unblock_user_post(user_id: int, db: Session = Depends(get_db),
                      user: m.User = Depends(get_current_user)):
    return _do_unblock(db, user, user_id)


@router.delete("/blocks/{user_id}")
def unblock_user_delete(user_id: int, db: Session = Depends(get_db),
                        user: m.User = Depends(get_current_user)):
    return _do_unblock(db, user, user_id)


@router.post("/users/{user_id}/block")
def block_user_alias(user_id: int, db: Session = Depends(get_db),
                     user: m.User = Depends(get_current_user)):
    return _do_block(db, user, user_id)


@router.post("/users/{user_id}/unblock")
def unblock_user_alias(user_id: int, db: Session = Depends(get_db),
                       user: m.User = Depends(get_current_user)):
    return _do_unblock(db, user, user_id)
