"""Dish rating routes (v1.1 feature 2B, D-117; app/tools/ratings.py). Both are 404 unless DISH_RATINGS=1.

POST /orders/{order_id}/ratings  {item_id, stars}   the first rating of a dish on your delivered order
PUT  /orders/{order_id}/ratings  {item_id, stars}   your one change, within 24 hours

The user comes only from the verified token. The body can't carry a user, a dish of another order, a count or an average.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import Field

from app import config
from app.api.cart import Body, Id
from app.api.deps import Conn, CurrentUser, respond
from app.tools.ratings import rate_dish


def ratings_on() -> None:
    """Route-level switch: off, these routes do not exist (404), whoever asks."""
    if not config.DISH_RATINGS:
        raise HTTPException(404, "Not Found")


router = APIRouter(tags=["ratings"], dependencies=[Depends(ratings_on)])
OrderId = Annotated[str, Path(max_length=40)]


class Rate(Body):
    item_id: Id
    stars: Annotated[int, Field(ge=1, le=5, strict=True)]


@router.post("/orders/{order_id}/ratings")
def rate(user: CurrentUser, conn: Conn, order_id: OrderId, body: Rate):
    return respond(rate_dish(conn, user.user_id, order_id, body.item_id, body.stars, edit=False))


@router.put("/orders/{order_id}/ratings")
def change_rating(user: CurrentUser, conn: Conn, order_id: OrderId, body: Rate):
    return respond(rate_dish(conn, user.user_id, order_id, body.item_id, body.stars, edit=True))
