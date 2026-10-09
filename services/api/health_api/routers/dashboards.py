import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import current_user
from ..models import Dashboard, DashboardWidget, User
from ..schemas import DashboardIn, DashboardOut, WidgetIn, WidgetOut

router = APIRouter(prefix="/dashboards", tags=["dashboards"])

H = "HKQuantityTypeIdentifier"
DEFAULT_WIDGETS = [
    ("bar", {"type": f"{H}StepCount", "range": "30d", "bucket": "day", "stat": "sum"}, 2, 1),
    ("number", {"type": f"{H}RestingHeartRate", "stat": "latest"}, 1, 1),
    ("number", {"type": f"{H}BodyMass", "stat": "latest"}, 1, 1),
    ("trend", {"type": f"{H}RestingHeartRate", "range": "90d", "bucket": "week", "stat": "avg"}, 2, 1),
    ("trend", {"type": f"{H}HeartRateVariabilitySDNN", "range": "90d", "bucket": "week", "stat": "avg"}, 2, 1),
    ("trend", {"type": f"{H}BodyMass", "range": "1y", "bucket": "month", "stat": "avg"}, 2, 1),
    ("bar", {"type": f"{H}ActiveEnergyBurned", "range": "30d", "bucket": "day", "stat": "sum"}, 2, 1),
]


def _out(d: Dashboard, widgets: list[DashboardWidget]) -> DashboardOut:
    ws = sorted(widgets, key=lambda w: w.position)
    return DashboardOut(
        id=d.id, name=d.name, position=d.position,
        widgets=[WidgetOut(id=w.id, kind=w.kind, title=w.title, config=w.config, width=w.width,
                           height=w.height, position=w.position) for w in ws],
    )


async def _load(db: AsyncSession, user: User, dashboard_id: uuid.UUID) -> Dashboard:
    d = await db.get(Dashboard, dashboard_id)
    if d is None or d.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dashboard nicht gefunden.")
    return d


async def _set_widgets(db: AsyncSession, d: Dashboard, widgets: list[WidgetIn]) -> list[DashboardWidget]:
    await db.execute(delete(DashboardWidget).where(DashboardWidget.dashboard_id == d.id))
    out = []
    for i, w in enumerate(widgets):
        row = DashboardWidget(dashboard_id=d.id, kind=w.kind, title=w.title, config=w.config,
                              position=i, width=w.width, height=w.height)
        db.add(row)
        out.append(row)
    await db.flush()
    return out


@router.get("", response_model=list[DashboardOut])
async def list_dashboards(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    dashboards = list(await db.scalars(select(Dashboard).where(Dashboard.user_id == user.id).order_by(Dashboard.position)))
    if not dashboards:  # erster Aufruf: sinnvolles Standard-Dashboard anlegen
        d = Dashboard(user_id=user.id, name="Übersicht" if user.locale == "de-CH" else "Overview", position=0)
        db.add(d)
        await db.flush()
        await _set_widgets(db, d, [WidgetIn(kind=k, config=c, width=w, height=h) for k, c, w, h in DEFAULT_WIDGETS])
        await db.commit()
        dashboards = [d]
    result = []
    for d in dashboards:
        ws = list(await db.scalars(select(DashboardWidget).where(DashboardWidget.dashboard_id == d.id)))
        result.append(_out(d, ws))
    return result


@router.post("", response_model=DashboardOut, status_code=status.HTTP_201_CREATED)
async def create_dashboard(body: DashboardIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    count = len(list(await db.scalars(select(Dashboard.id).where(Dashboard.user_id == user.id))))
    if count >= 20:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Maximal 20 Dashboards.")
    d = Dashboard(user_id=user.id, name=body.name, position=count)
    db.add(d)
    await db.flush()
    ws = await _set_widgets(db, d, body.widgets)
    await db.commit()
    return _out(d, ws)


@router.put("/{dashboard_id}", response_model=DashboardOut)
async def update_dashboard(dashboard_id: uuid.UUID, body: DashboardIn, user: User = Depends(current_user),
                           db: AsyncSession = Depends(get_session)):
    d = await _load(db, user, dashboard_id)
    d.name = body.name
    ws = await _set_widgets(db, d, body.widgets)
    await db.commit()
    return _out(d, ws)


@router.delete("/{dashboard_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_dashboard(dashboard_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    d = await _load(db, user, dashboard_id)
    await db.delete(d)
    await db.commit()
