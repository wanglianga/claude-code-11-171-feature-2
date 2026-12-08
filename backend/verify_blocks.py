"""个人屏蔽 + 讨论阅读投影端到端验证（经 FastAPI 路由与真实登录令牌）。

运行：cd backend && ../.venv/bin/python verify_blocks.py
每次先重建 0-1 种子库，再构造本题八节点样例与全部演示场景。

选定契约（本系统唯一实现）：placeholder 无正文占位。
八节点样例：A 主帖；B1 回 A；C 回 B1；D 回 A；B2(B 再回 D)；E 回 B2；
F 回 A；G 回 F。读者 R 只屏蔽 B：
- 占位契约下 R 可见 6 条非 B 正文（A/C/D/E/F/G）+ 2 个 B 无正文占位（B1/B2）；
- B 的独有正文标记不得出现在 R 收到的任何原始响应文本中（不是全送再前端隐藏）；
- C/E 引用 B 的快照对 R 是不可展开占位；
- 版务岗位视图、通知口径、解除重建、双向屏蔽、同刻、编辑引用、撤资格后解除均覆盖。
"""
import sys

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.database import SessionLocal
from app import models as m
from app import services as svc
from app.security import hash_password
import seed_data

PASSWORD = "pass1234"
fails: list[str] = []
passes = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global passes
    if cond:
        passes += 1
        print(f"[PASS] {name}")
    else:
        fails.append(name)
        print(f"[FAIL] {name} — {detail}")


seed_data.build()
client = TestClient(app)
db = SessionLocal()


# ---------- 构造工具 ----------
def make_user(username: str, display: str) -> m.User:
    u = m.User(username=username, display_name=display,
               password_hash=hash_password(PASSWORD))
    db.add(u)
    db.flush()
    return u


def make_community(slug: str, name: str, owner: m.User) -> m.Community:
    c = m.Community(slug=slug, name=name, description="屏蔽投影验证社区",
                    rules="验证规则：个人屏蔽不影响版务授权。", owner_id=owner.id,
                    created_day=1)
    db.add(c)
    db.flush()
    return c


def join_community(user: m.User, c: m.Community, owner: m.User, day: int = 1) -> None:
    svc.apply_membership(db, user, c, day)
    svc.decide_membership(db, owner, c, user.id, True, "验证基线批准", day)


def login(username: str) -> dict:
    r = client.post("/api/auth/login", json={"username": username, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def post_json(h: dict, path: str, payload: dict):
    return client.post(path, headers=h, json=payload)


def get_json(h: dict, path: str):
    return client.get(path, headers=h)


def approve_share(h_mod: dict, community_id: int, post_id: int) -> None:
    q = get_json(h_mod, f"/api/communities/{community_id}/review-queue").json()
    item = next(x for x in q if x["post_id"] == post_id and x["status"] == "pending")
    r = post_json(h_mod, f"/api/review-items/{item['id']}/decision",
                 {"approve": True, "reason": "验证批准"})
    assert r.status_code == 200, r.text


def create_approved_post(h_author: dict, cid: int, title: str, body: str,
                         h_mod: dict) -> dict:
    r = post_json(h_author, "/api/posts",
                  {"title": title, "body": body, "community_ids": [cid]})
    assert r.status_code == 200, r.text
    p = r.json()
    share_id = next(s["share_id"] for s in p["shares"] if s["community_id"] == cid)
    approve_share(h_mod, cid, p["id"])
    return {"post_id": p["id"], "share_id": share_id}


def reply(h: dict, share_id: int, body: str, source_id: int | None = None) -> dict:
    payload = {"body": body}
    if source_id is not None:
        payload["source_reply_id"] = source_id
    r = post_json(h, f"/api/shares/{share_id}/replies", payload)
    assert r.status_code == 200, r.text
    return r.json()


def raw_leak(name: str, raw_texts: list[str], forbidden: list[str]) -> None:
    """核心安全断言：读者收到的原始响应里不得出现被屏蔽者的独有标记。"""
    blob = "\n".join(raw_texts)
    leaked = [t for t in forbidden if t in blob]
    check(name, not leaked, f"原始响应泄露标记：{leaked}")


# ---------- 构造八节点样例社区 blk8 ----------
mod8 = make_user("blk8_mod", "八节点版务")
reader = make_user("blk8_reader", "读者R")
user_a = make_user("blk8_a", "作者A")
user_b = make_user("blk8_b", "成员B")
user_c = make_user("blk8_c", "成员C")
user_d = make_user("blk8_d", "成员D")
user_e = make_user("blk8_e", "成员E")
user_f = make_user("blk8_f", "成员F")
user_g = make_user("blk8_g", "成员G")
c8 = make_community("blk8", "八节点屏蔽样例区", mod8)
for u in (reader, user_a, user_b, user_c, user_d, user_e, user_f, user_g):
    join_community(u, c8, mod8)
db.commit()

h_mod8, hR = login("blk8_mod"), login("blk8_reader")
hA, hB = login("blk8_a"), login("blk8_b")
hC, hD = login("blk8_c"), login("blk8_d")
hE, hF, hG = login("blk8_e"), login("blk8_f"), login("blk8_g")

A_TITLE = "ZB8主帖标题_A_7QK2"
A_BODY = "ZB8_A_BODY_0001 这是A主帖的独有正文标记（青木-A），八节点样例根帖。"
B1_BODY = "ZB8_B1_BODY_1111 我是B的第一条回复独有正文，暗号蓝鹦鹉-B1。"
C_BODY = "ZB8_C_BODY_2222 C的有用解释：顺着B1补充操作步骤，独有标记绿海龟-C。"
D_BODY = "ZB8_D_BODY_3333 D另起一支回复A，独有标记黄鹿-D。"
B2_BODY = "ZB8_B2_BODY_4444 B再回D的第二条节点独有正文，暗号红狐狸-B2。"
E_BODY = "ZB8_E_BODY_5555 E解释B2的观点并给出资料，独有标记紫蜂鸟-E。"
F_BODY = "ZB8_F_BODY_6666 F回A的另一支，独有标记白鹤-F。"
G_BODY = "ZB8_G_BODY_7777 G回F的后续，独有标记黑金-G。"
B_MARKERS = ["ZB8_B1_BODY_1111", "蓝鹦鹉-B1", "ZB8_B2_BODY_4444", "红狐狸-B2"]

post8 = create_approved_post(hA, c8.id, A_TITLE, A_BODY, h_mod8)
sid8 = post8["share_id"]

b1 = reply(hB, sid8, B1_BODY)                 # B 回 A（根回复）
c1 = reply(hC, sid8, C_BODY, source_id=b1["id"])   # C 回 B1（带引用快照）
d1 = reply(hD, sid8, D_BODY)                   # D 回 A
b2 = reply(hB, sid8, B2_BODY, source_id=d1["id"])  # B 再回 D
e1 = reply(hE, sid8, E_BODY, source_id=b2["id"])    # E 回第二条 B
f1 = reply(hF, sid8, F_BODY)                   # F 回 A
g1 = reply(hG, sid8, G_BODY, source_id=f1["id"])    # G 回 F
db.commit()

# ---------- 场景 1：R 屏蔽 B，八节点投影与原始流量不泄露 ----------
r = post_json(hR, f"/api/blocks/{user_b.id}", {})
check("屏蔽 B 返回 200 且为 B 的屏蔽记录", r.status_code == 200
      and r.json()["blocked_user"]["id"] == user_b.id, r.text)
r = post_json(hR, f"/api/blocks/{user_b.id}", {})
check("重复屏蔽幂等（不产生重复行）", r.status_code == 200
      and len(get_json(hR, "/api/blocks").json()["blocks"]) == 1)
check("不能屏蔽自己", post_json(hR, f"/api/blocks/{reader.id}", {}).status_code == 400)

tree_resp = get_json(hR, f"/api/shares/{sid8}/replies")
check("R 取讨论树 200", tree_resp.status_code == 200, tree_resp.text)
tree = tree_resp.json()
check("树仍返回全部 7 个回复节点（占位不删节点）", len(tree) == 7, f"len={len(tree)}")

# 主帖视图：R 未屏蔽 A，A 正文完整（先取，供下方标记核对与流量扫描复用）
share_resp = get_json(hR, f"/api/shares/{sid8}")
sv = share_resp.json()
check("R 读 A 主帖仍为 full 且含 A 独有标记",
      share_resp.status_code == 200 and sv["display_mode"] == "full"
      and A_BODY in (sv["body"] or "") and sv["projection_contract"] == "placeholder")

by_id = {n["id"]: n for n in tree}
ph = [n for n in tree if n.get("node_kind") == "blocked_placeholder"]
check("恰好 2 个 B 无正文占位节点（B1/B2）",
      len(ph) == 2 and {n["id"] for n in ph} == {b1["id"], b2["id"]},
      f"placeholders={[(n['id'], n.get('node_kind')) for n in tree]}")
check("占位节点正文为 null 且作者仍是 B（名单内身份可解释位置）",
      all(n["body"] is None and n["author"]["id"] == user_b.id
          and n["hidden"] is True and n["placeholder_text"] for n in ph))
check("B1 是根节点（回主帖 A），B2 父边指向 D",
      by_id[b1["id"]]["parent_id"] is None and by_id[b2["id"]]["parent_id"] == d1["id"])
check("C 的父边指向 B1、E 的父边指向 B2、G 父边指向 F",
      by_id[c1["id"]]["parent_id"] == b1["id"]
      and by_id[e1["id"]]["parent_id"] == b2["id"]
      and by_id[g1["id"]]["parent_id"] == f1["id"])

visible_bodies = "\n".join(n["body"] or "" for n in tree)
for marker, label in [("ZB8_C_BODY_2222", "C 的合法解释保留（占位契约比整支隐藏多保住 C/E）"),
                      ("ZB8_D_BODY_3333", "D 正文保留"),
                      ("ZB8_E_BODY_5555", "E 的合法解释保留"),
                      ("ZB8_F_BODY_6666", "F 正文保留"),
                      ("ZB8_G_BODY_7777", "G 正文保留")]:
    check(f"R 树中可见 {label}", marker in visible_bodies, marker)
check("A 主帖正文在帖视图完整可见（A 非回复节点，不在回复树内）",
      A_BODY in (share_resp.json().get("body") or ""))
check("R 树中不含 B1/B2 任何独有标记",
      not any(mk in tree_resp.text for mk in B_MARKERS), tree_resp.text)

# C/E 引用 B 的部分：不可展开占位，C/E 自写部分仍在
qc = by_id[c1["id"]]["quote"]
qe = by_id[e1["id"]]["quote"]
check("C 回复上的引用变为 B 的不可展开占位",
      qc is not None and qc["blocked_by_viewer"] is True and qc["body"] is None
      and qc["source_reply_id"] == b1["id"] and "屏蔽" in (qc["hint"] or ""), str(qc))
check("E 回复上的引用变为 B2 的不可展开占位",
      qe is not None and qe["blocked_by_viewer"] is True and qe["body"] is None
      and qe["source_reply_id"] == b2["id"] and "屏蔽" in (qe["hint"] or ""), str(qe))
check("C/E 自写正文未被投影误伤",
      by_id[c1["id"]]["body"] == C_BODY and by_id[e1["id"]]["body"] == E_BODY)

# 搜索：B 标记零命中；C/A 标记命中且摘要不含 B
search_b = post_json(hR, "/api/search", {"keyword": "ZB8_B1_BODY_1111"}).json()
search_b2 = post_json(hR, "/api/search", {"keyword": "红狐狸-B2"}).json()
search_c = post_json(hR, "/api/search", {"keyword": "ZB8_C_BODY_2222"}).json()
search_a = post_json(hR, "/api/search", {"keyword": "ZB8_A_BODY_0001"}).json()
check("R 搜索 B1 独有标记无任何结果", search_b == [], str(search_b))
check("R 搜索 B2 中文暗号无结果", search_b2 == [], str(search_b2))
check("R 搜 C 标记命中 C 的回复且摘要为 C 自写",
      len(search_c) == 1 and search_c[0]["kind"] == "reply"
      and search_c[0]["reply_id"] == c1["id"] and "ZB8_C_BODY_2222" in search_c[0]["snippet"])
check("R 搜 A 标记命中主帖",
      any(h["kind"] == "post" and h["share_id"] == sid8 for h in search_a), str(search_a))

# 成员列表的屏蔽态（仅本人视角）
members_r = get_json(hR, f"/api/communities/{c8.id}/members").json()
m_b_row = next(m for m in members_r if m["user"]["id"] == user_b.id)
check("成员表对 R 标注 B 为 blocked_by_me=true", m_b_row["blocked_by_me"] is True)
members_b = get_json(hB, f"/api/communities/{c8.id}/members").json()
m_r_row = next(m for m in members_b if m["user"]["id"] == reader.id)
check("B 的成员视图中 R 未被标注屏蔽（关系不向对方公开）", m_r_row["blocked_by_me"] is False)
check("B 自己的屏蔽名单为空（看不到 R 屏蔽了他）",
      get_json(hB, "/api/blocks").json()["blocks"] == [])

# 对照：未屏蔽者 F 看到全部 8 节点正文（含 B 与引用快照），证明服务端数据未删、投影因人而异
tree_f = get_json(hF, f"/api/shares/{sid8}/replies").json()
f_blob = "\n".join(n["body"] or "" for n in tree_f) + "\n" + "\n".join(
    (n.get("quote") or {}).get("body") or "" for n in tree_f)
check("未屏蔽者 F 能看到 B1/B2 正文与 C/E 引用快照（数据完好）",
      all(mk in f_blob for mk in B_MARKERS)
      and all(n.get("node_kind") != "blocked_placeholder" for n in tree_f))

# R 的全部相关原始响应流量统一扫描
r_traffic = [tree_resp.text, share_resp.text,
             post_json(hR, "/api/search", {"keyword": "鹦鹉"}).text,
             get_json(hR, "/api/notifications").text,
             get_json(hR, f"/api/communities/{c8.id}/shares").text,
             get_json(hR, f"/api/communities/{c8.id}/members").text]
raw_leak("R 的树/帖/搜索/通知/社区列表/成员原始流量均无 B 标记", r_traffic, B_MARKERS)

# ---------- 场景 2：作者编辑引用（C5 改自己回复与引用来源），投影仍不泄 B ----------
c5 = make_user("blk8_c5", "成员C5编辑者")
join_community(c5, c8, mod8)
db.commit()
hC5 = login("blk8_c5")
q5 = reply(hC5, sid8, "ZB5_C5_V1 编辑前的自写解释。", source_id=b1["id"])
edit1 = post_json(hC5, f"/api/replies/{q5['id']}/edit",
                  {"body": "ZB5_C5_V2_EDITED 作者编辑后的自写解释（引用仍指向 B1）。"})
check("作者可编辑本人回复", edit1.status_code == 200
      and edit1.json()["body"].startswith("ZB5_C5_V2_EDITED"), edit1.text)
edit2 = post_json(hC5, f"/api/replies/{q5['id']}/edit",
                  {"body": "ZB5_C5_V3_REPOINT 编辑后改挂引用到 B2。",
                   "source_reply_id": b2["id"]})
check("编辑时可改挂引用来源并重新冻结", edit2.status_code == 200
      and edit2.json()["quote"]["source_reply_id"] == b2["id"], edit2.text)
# R 视角：C5 编辑后正文可见，引用 B2 仍是不可展开占位
tree_r2 = get_json(hR, f"/api/shares/{sid8}/replies").json()
n5 = next(n for n in tree_r2 if n["id"] == q5["id"])
check("R 看到 C5 编辑后的自写正文", "ZB5_C5_V3_REPOINT" in (n5["body"] or ""))
check("R 视角 C5 改挂后的 B2 引用仍为占位且无正文",
      n5["quote"] is not None and n5["quote"]["blocked_by_viewer"] is True
      and n5["quote"]["body"] is None)
check("R 原始树流量仍无任何 B 标记（含编辑后的引用）",
      not any(mk in get_json(hR, f"/api/shares/{sid8}/replies").text for mk in B_MARKERS))
# C5 本人未屏蔽 B：引用快照按其权限完整可见
tree_c5 = get_json(hC5, f"/api/shares/{sid8}/replies").json()
n5c = next(n for n in tree_c5 if n["id"] == q5["id"])
check("引用作者本人视角引用快照完整（投影只对屏蔽者生效）",
      n5c["quote"] is not None and n5c["quote"]["body"] == B2_BODY)
# 非作者不能编辑他人回复
check("R 不能编辑 C5 的回复（403）",
      post_json(hR, f"/api/replies/{q5['id']}/edit", {"body": "篡改"}).status_code == 403)

# ---------- 场景 3：版务工作视图不受个人屏蔽影响，未办举报不逃逸 ----------
rep = post_json(hR, f"/api/communities/{c8.id}/reports", {
    "target_type": "reply", "target_id": b1["id"],
    "reason": "ZB7_REPORT_REASON 举报 B1 含违规内容，请版务核对",
    "detail": "读者 R 已个人屏蔽 B，但仍提交举报"})
check("屏蔽者仍可举报被屏蔽者的回复", rep.status_code == 200, rep.text)
rp_id = rep.json()["id"]
# 版务 mod8 本人也屏蔽 B（个人边界与岗位责任分离）
post_json(h_mod8, f"/api/blocks/{user_b.id}", {})
reports = get_json(h_mod8, f"/api/communities/{c8.id}/reports").json()
rp_row = next(x for x in reports if x["id"] == rp_id)
tv = rp_row.get("target_view") or {}
check("版务举报列表附被举报回复原文（岗位视图）",
      tv.get("body") == B1_BODY and tv.get("author_id") == user_b.id, str(tv)[:200])
check("举报清单仍含举报人身份", rp_row["reporter"]["id"] == reader.id)
# 版务以“普通阅读者”身份打开讨论树时，个人屏蔽照样投影（两种含义各自成立）
mod_tree = get_json(h_mod8, f"/api/shares/{sid8}/replies").text
check("版务个人阅读视图仍按其屏蔽投影（树响应无 B1 标记）",
      "ZB8_B1_BODY_1111" not in mod_tree)
# 版务办结举报：个人屏蔽不能逃掉未办举报
res = post_json(h_mod8, f"/api/reports/{rp_id}/resolve",
                {"outcome": "resolved", "mod_note": "ZB7_MOD_NOTE 版务已核对 B1 原文并处置，举报结案。"})
check("版务可在个人屏蔽状态下办结针对 B 的未办举报",
      res.status_code == 200 and res.json()["status"] == "resolved", res.text)
# 普通成员拿不到举报清单
check("普通成员不能访问举报清单",
      get_json(hR, f"/api/communities/{c8.id}/reports").status_code == 403)

# ---------- 场景 4：社区正式下架 B2 后，解除屏蔽不恢复下架内容 ----------
rm = post_json(h_mod8, f"/api/replies/{b2['id']}/moderator-remove",
               {"reason": "ZB6_GOV_REMOVE 版务正式移除 B2：内容违反本区规则"})
check("版务可带理由移除 B2", rm.status_code == 200
      and rm.json()["status"] == "removed", rm.text)
# 推进 2 个逻辑日，模拟屏蔽经过的时间（节点原始逻辑日不改写）
db.rollback()
svc.advance_day(db, 2)
db.commit()
b_notes_before = db.scalars(select(m.Notification).where(
    m.Notification.user_id == user_b.id)).all()
b_note_count_before = len(b_notes_before)
# R 解除对 B 的屏蔽
un = post_json(hR, f"/api/blocks/{user_b.id}/unblock", {})
check("R 解除屏蔽 200", un.status_code == 200 and un.json()["ok"] is True, un.text)
check("解除后屏蔽名单为空", get_json(hR, "/api/blocks").json()["blocks"] == [])
b_notes_after = db.scalars(select(m.Notification).where(
    m.Notification.user_id == user_b.id)).all()
check("解除屏蔽不向 B 补发任何通知", len(b_notes_after) == b_note_count_before,
      f"before={b_note_count_before} after={len(b_notes_after)}")
check("B 的通知中没有任何‘解除屏蔽’字样",
      all("解除屏蔽" not in (n.text or "") for n in b_notes_after))
tree_un = get_json(hR, f"/api/shares/{sid8}/replies").json()
ub = {n["id"]: n for n in tree_un}
check("解除后 B1（有效回复）按当前状态重建可读：正文恢复",
      ub[b1["id"]]["body"] == B1_BODY and ub[b1["id"]]["node_kind"] == "reply")
check("解除后 B2 仍为社区下架状态，个人解除不恢复禁文",
      ub[b2["id"]]["status"] == "removed" and ub[b2["id"]]["body"] is None
      and "ZB6_GOV_REMOVE" in (ub[b2["id"]]["reason"] or ""))
check("解除重建不改写节点原始逻辑日（B1 仍为第1日）",
      ub[b1["id"]]["created_day"] == 1 and ub[b2["id"]]["created_day"] == 1)
check("解除后 R 搜索 B1 标记重新命中（按当前资格/状态重建）",
      any(h.get("reply_id") == b1["id"]
          for h in post_json(hR, "/api/search", {"keyword": "ZB8_B1_BODY_1111"}).json()))

# ---------- 场景 5：屏蔽主帖作者 ----------
mod2 = make_user("blk2_mod", "二区版务")
a2 = make_user("blk2_a2", "主帖作者A2")
r2 = make_user("blk2_r2", "读者R2")
c2 = make_user("blk2_c2", "二区成员C2")
c9 = make_community("blk9", "屏蔽主帖作者区", mod2)
for u in (mod2, a2, r2, c2):
    join_community(u, c9, mod2)
db.commit()
h_mod2, hA2, hR2, hC2 = (login("blk2_mod"), login("blk2_a2"),
                          login("blk2_r2"), login("blk2_c2"))
P2_TITLE = "ZB2_TITLE_AA_9X"
P2_BODY = "ZB2_POST_BODY_AA_0002 屏蔽主帖作者场景的独有正文，暗号雪山莲。"
p2 = create_approved_post(hA2, c9.id, P2_TITLE, P2_BODY, h_mod2)
r2_reply = reply(hC2, p2["share_id"], "ZB2_C2_BODY 主帖下 C2 的合法后续解释。")
post_json(hR2, f"/api/blocks/{a2.id}", {})
sv2 = get_json(hR2, f"/api/shares/{p2['share_id']}").json()
check("屏蔽主帖作者后帖视图为 blocked_author 占位且无标题正文",
      sv2["display_mode"] == "blocked_author" and sv2["title"] is None
      and sv2["body"] is None and "屏蔽" in (sv2["blocked_author_placeholder"] or ""), str(sv2)[:200])
check("R2 帖视图原始响应不含主帖标题/正文标记",
      P2_TITLE not in get_json(hR2, f"/api/shares/{p2['share_id']}").text
      and "ZB2_POST_BODY_AA_0002" not in get_json(hR2, f"/api/shares/{p2['share_id']}").text)
tree2 = get_json(hR2, f"/api/shares/{p2['share_id']}/replies").json()
check("屏蔽主帖作者不隐藏其下 C2 的合法回复",
      any(n["id"] == r2_reply["id"] and "ZB2_C2_BODY" in (n["body"] or "") for n in tree2))
shares_list_raw = get_json(hR2, f"/api/communities/{c9.id}/shares").text
check("社区帖子列表同样不泄露被屏蔽主帖标题/正文",
      P2_TITLE not in shares_list_raw and "雪山莲" not in shares_list_raw)
post_detail = get_json(hR2, f"/api/posts/{p2['post_id']}")
check("共享稿详情接口也投影被屏蔽作者标题",
      post_detail.status_code == 200 and post_detail.json().get("title") is None
      and P2_TITLE not in post_detail.text)
post_json(hR2, f"/api/blocks/{a2.id}/unblock", {})
sv2b = get_json(hR2, f"/api/shares/{p2['share_id']}").json()
check("解除屏蔽主帖作者后按当前状态恢复完整主帖",
      sv2b["display_mode"] == "full" and P2_BODY in (sv2b["body"] or ""))

# ---------- 场景 6：双向屏蔽 ----------
mx = make_user("blkx_x", "双向X")
my = make_user("blky_y", "双向Y")
join_community(mx, c8, mod8)
join_community(my, c8, mod8)
db.commit()
hX, hY = login("blkx_x"), login("blky_y")
x_node = reply(hX, sid8, "ZBMX_X_BODY_3001 X 的独有正文，暗号左叶-X。")
y_node = reply(hY, sid8, "ZBMY_Y_BODY_4001 Y 的独有正文，暗号右叶-Y。")
post_json(hX, f"/api/blocks/{my.id}", {})
post_json(hY, f"/api/blocks/{mx.id}", {})
tx = get_json(hX, f"/api/shares/{sid8}/replies").text
ty = get_json(hY, f"/api/shares/{sid8}/replies").text
check("双向屏蔽：X 的响应无 Y 标记且 Y 为占位",
      "ZBMY_Y_BODY_4001" not in tx and "右叶-Y" not in tx
      and any(n["id"] == y_node["id"] and n["node_kind"] == "blocked_placeholder"
              for n in get_json(hX, f"/api/shares/{sid8}/replies").json()))
check("双向屏蔽：Y 的响应无 X 标记且 X 为占位",
      "ZBMX_X_BODY_3001" not in ty and "左叶-X" not in ty
      and any(n["id"] == x_node["id"] and n["node_kind"] == "blocked_placeholder"
              for n in get_json(hY, f"/api/shares/{sid8}/replies").json()))
check("双向屏蔽后 X 搜不到 Y 标记、Y 搜不到 X 标记",
      post_json(hX, "/api/search", {"keyword": "ZBMY_Y_BODY_4001"}).json() == []
      and post_json(hY, "/api/search", {"keyword": "ZBMX_X_BODY_3001"}).json() == [])
# 互不影响对方的社区资格与发帖能力
check("被双向屏蔽不剥夺社区资格：Y 仍可在本区回复",
      reply(hY, sid8, "ZBMY_Y_AFTER 屏蔽关系不影响 Y 的社区发言资格。")["id"] is not None)

# ---------- 场景 7：屏蔽与发回复同刻（两种先后次序 + 未读口径） ----------
# R 自己做主帖作者，B 在其帖下回复；先建帖并完成审批（R 会收到审批通知），
# 再清空 R 的通知，精确观察后续来自 B 的回复提醒口径。
pR = create_approved_post(hR, c8.id, "ZB4_R_POST 读者R自己的主帖",
                          "ZB4_R_POST_BODY 用于同刻场景的 R 主帖。", h_mod8)
sidR = pR["share_id"]
post_json(hR, "/api/notifications/read-all", {})
# 次序 A：B 先发回复（生成给 R 的提醒）→ R 再屏蔽 B
b_pre = reply(hB, sidR, "ZB4_B_PRE_BLOCK_5001 屏蔽前 B 的回复，暗号晨钟-Bpre。")
notes_r = get_json(hR, "/api/notifications").json()
n_pre = next(n for n in notes_r if n.get("ref_id") == b_pre["id"] and n["type"] == "reply_new")
check("B 回复 R 的主帖生成 reply_new 提醒", n_pre is not None and n_pre["is_read"] is False)
summ_before_block = get_json(hR, "/api/notifications/unread-summary").json()
check("屏蔽前未读口径把该提醒计为可取",
      summ_before_block["unread_visible"] >= 1 and summ_before_block["unread_hidden_blocked"] == 0)
post_json(hR, f"/api/blocks/{user_b.id}", {})  # R 重新屏蔽 B（场景4解除后再屏蔽）
notes_r2 = get_json(hR, "/api/notifications").json()
n_pre2 = next(n for n in notes_r2 if n.get("ref_id") == b_pre["id"])
check("屏蔽后历史提醒被投影为不可打开并附原因",
      n_pre2["content_available"] is False and "屏蔽" in (n_pre2["unavailable_reason"] or ""),
      str(n_pre2)[:200])
summ = get_json(hR, "/api/notifications/unread-summary").json()
check("未读数只数可取未读：1 条总未读中 0 条可取、1 条屏蔽隐藏且给原因",
      summ["unread_total"] == 1 and summ["unread_visible"] == 0
      and summ["unread_hidden_blocked"] == 1 and bool(summ["reason"]), str(summ))
tree_r_pre = get_json(hR, f"/api/shares/{sidR}/replies").text
check("次序A：屏蔽后该历史 B 回复正文不进 R 的树响应",
      "ZB4_B_PRE_BLOCK_5001" not in tree_r_pre and "晨钟-Bpre" not in tree_r_pre)
# 次序 B：屏蔽生效后 B 再发新回复 → 提醒在生成侧抑制，树投影隐藏
b_post = reply(hB, sidR, "ZB4_B_POST_BLOCK_5002 屏蔽后 B 的新回复，暗号暮鼓-Bpost。")
notes_r3 = get_json(hR, "/api/notifications").json()
check("屏蔽后 B 的新回复不再为 R 生成提醒（列表无该 ref）",
      all(not (n.get("ref_type") == "reply" and n.get("ref_id") == b_post["id"])
          for n in notes_r3))
db_notes = db.scalars(select(m.Notification).where(
    m.Notification.user_id == reader.id,
    m.Notification.ref_type == "reply",
    m.Notification.ref_id == b_post["id"])).all()
check("数据库中确实没有给 R 的该条新回复通知", len(db_notes) == 0)
tree_r_post = get_json(hR, f"/api/shares/{sidR}/replies").json()
bp_node = next(n for n in tree_r_post if n["id"] == b_post["id"])
check("次序B：屏蔽后 B 的同刻新回复以占位节点下发且无正文",
      bp_node["node_kind"] == "blocked_placeholder" and bp_node["body"] is None
      and "ZB4_B_POST_BLOCK_5002" not in get_json(hR, f"/api/shares/{sidR}/replies").text)
# 屏蔽不影响 R 本人发回复
r_own = reply(hR, sidR, "ZB4_R_OWN_REPLY_5003 R 在屏蔽 B 的同时自己发的回复。")
tree_r_own = get_json(hR, f"/api/shares/{sidR}/replies").json()
check("屏蔽期间 R 本人仍可发帖且自己正文完整可见",
      any(n["id"] == r_own["id"] and "ZB4_R_OWN_REPLY_5003" in (n["body"] or "")
          for n in tree_r_own))
# R 仍可对 B 的占位节点提交举报（责任通道）
rep2 = post_json(hR, f"/api/communities/{c8.id}/reports", {
    "target_type": "reply", "target_id": b_post["id"],
    "reason": "ZB7_REPORT2 对屏蔽同刻 B 新回复的举报"})
check("R 可对屏蔽状态下的 B 新回复提交举报", rep2.status_code == 200, rep2.text)

# ---------- 场景 8：被移出社区后解除屏蔽（独立社区，资格状态联动） ----------
mod6 = make_user("blk6_mod", "六区版务")
r6 = make_user("blk6_r6", "读者R6")
b6 = make_user("blk6_b6", "成员B6")
a6 = make_user("blk6_a6", "六区主帖作者A6")
c6 = make_community("blk6", "撤资格后解除区", mod6)
for u in (mod6, r6, b6, a6):
    join_community(u, c6, mod6)
db.commit()
h_mod6, hR6, hB6, hA6 = (login("blk6_mod"), login("blk6_r6"),
                         login("blk6_b6"), login("blk6_a6"))
p6 = create_approved_post(hA6, c6.id, "ZB6_POST_A6 六区主帖",
                          "ZB6_A6_BODY 六区主帖正文。", h_mod6)
b6_reply = reply(hB6, p6["share_id"], "ZB6_B6_BODY_6001 B6 在被撤资格前的回复。")
post_json(hR6, f"/api/blocks/{b6.id}", {})
check("R6 屏蔽 B6 后树中无 B6 标记",
      "ZB6_B6_BODY_6001" not in get_json(hR6, f"/api/shares/{p6['share_id']}/replies").text)
rm6 = post_json(h_mod6, f"/api/communities/{c6.id}/remove-membership",
                {"user_id": b6.id, "reason": "ZB6_REMOVE_MEMBER 版务撤销 B6 本区资格"})
check("版务可撤销 B6 本区成员资格", rm6.status_code == 200
      and rm6.json()["status"] == "removed", rm6.text)
# B6 撤资格后不能再读本区（成员资格实时失效）
check("B6 撤资格后访问本区帖被 403",
      get_json(hB6, f"/api/shares/{p6['share_id']}").status_code == 403)
# R6 仍是成员；解除屏蔽后 B6 依法保留的回复按当前状态重建
post_json(hR6, f"/api/blocks/{b6.id}/unblock", {})
tree6 = get_json(hR6, f"/api/shares/{p6['share_id']}/replies").json()
n6 = next(n for n in tree6 if n["id"] == b6_reply["id"])
check("R6 解除屏蔽后：B6 回复作为合法保留讨论重新可读（撤资格不删回复）",
      "ZB6_B6_BODY_6001" in (n6["body"] or "") and n6["status"] == "active", str(n6)[:200])
b6_notes = db.scalars(select(m.Notification).where(
    m.Notification.user_id == b6.id)).all()
check("B6 只收到撤资格通知，未收到解除屏蔽通知",
      any("成员资格已被撤销" in n.text for n in b6_notes)
      and all("解除屏蔽" not in n.text for n in b6_notes))

# ---------- 汇总 ----------
db.close()
print("\n" + "=" * 60)
print(f"个人屏蔽投影验证汇总：{passes} 通过，{len(fails)} 失败")
if fails:
    print("失败项：" + "；".join(fails))
    sys.exit(1)
print("全部屏蔽投影场景断言通过。")
sys.exit(0)
