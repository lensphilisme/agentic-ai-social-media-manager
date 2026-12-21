from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, load_only
from backend.api.routes.posts import post_response
from backend.api.schemas.post import PostResponse
from backend.db.session import get_db
from backend.models.post import Post

router = APIRouter()


def parse_time(raw: str) -> datetime:
    try:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        # Normalise to UTC like every other bound parser (wave 109):
        # an aware edge bound (9999-12-31T23:59-05:00) has no UTC
        # form and must 422 here instead of reaching the DB bind.
        return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None
                else value.astimezone(timezone.utc))
    except (ValueError, OverflowError):
        raise HTTPException(422, "Dates must use ISO 8601 format") from None


@router.get("")
def list_posts(agent_id: int | None = None, page_id: int | None = None, status: str | None = None,
               approved: bool | None = None, since_iso: str | None = None, limit: int = 50,
               offset: int = 0, q: str | None = None, from_iso: str | None = None,
               to_iso: str | None = None, order: str = "newest",
               summary: bool = False,
               db: Session = Depends(get_db)) -> list:
    """Post list. ``summary=true`` (wave 44) omits ``content_json``
    (carousel slides/caption payload — profiled at ~5KB of the ~5KB
    per row, 1.0MB at limit=200) for list views that never render it;
    fetch ``GET /posts/{id}`` for the full draft payload. Content
    itself stays whole: list rows seed the editor, and a truncated
    caption saved back would corrupt the post. Default response is
    byte-for-byte the pre-wave shape."""
    if not 1 <= limit <= 200 or not 0 <= offset <= 100000 or order not in {"newest", "scheduled"}:
        raise HTTPException(422, "Invalid pagination or ordering")
    # Column-only either way: generation/request keys and other
    # internal columns never cross the wire for a list.
    fields = [getattr(Post, name) for name in PostResponse.model_fields
              if not (summary and name == "content_json")]
    query = db.query(Post).options(load_only(*fields))
    if agent_id is not None: query = query.filter(Post.agent_id == agent_id)
    if page_id is not None: query = query.filter(Post.page_id == page_id)
    if status:
        statuses = status.split(",")
        query = query.filter(Post.post_status.in_(statuses))
    if approved is not None: query = query.filter(Post.approved == approved)
    if since_iso: query = query.filter(Post.published_time >= parse_time(since_iso))
    if from_iso: query = query.filter(Post.scheduled_time >= parse_time(from_iso))
    if to_iso: query = query.filter(Post.scheduled_time < parse_time(to_iso))
    if q: query = query.filter(Post.content.ilike("%" + q[:200].replace("%", "\\%").replace("_", "\\_") + "%", escape="\\"))
    query = query.order_by(Post.scheduled_time.asc(), Post.id.asc()) if order == "scheduled" else query.order_by(Post.id.desc())
    posts = query.offset(offset).limit(limit).all()
    if not summary:
        return [post_response(post) for post in posts]
    out = []
    for post in posts:
        values = {field: (None if field == "content_json"
                          else getattr(post, field))
                  for field in PostResponse.model_fields}
        values['media_urls'] = values['media_urls'] or []
        out.append(PostResponse(**values))
    return out
