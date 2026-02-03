import json
import aio_pika
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .database import engine, Base, get_db
from .models import Task, TaskStatus
from .schemas import TaskCreate, TaskRead
from .config import settings


# Инициализация ресурсов при старте приложения
@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    connection = await aio_pika.connect_robust(str(settings.RABBITMQ_URL))
    channel = await connection.channel()
    
    await channel.declare_queue("tasks_queue", durable=True)

    # Сохраняем в state, чтобы вытащить в эндпоинтах
    app.state.rabbit_connection = connection
    app.state.rabbit_channel = channel

    yield 

    await connection.close()


app = FastAPI(title="Async Task Service", lifespan=lifespan)


@app.post("/tasks", response_model=TaskRead, status_code=201)
async def create_task(
    payload: TaskCreate, 
    request: Request,  # Добавлем request, чтобы достать state
    db: AsyncSession = Depends(get_db)
):
    new_task = Task(payload=payload.payload, status=TaskStatus.PENDING)
    db.add(new_task)
    await db.commit()
    await db.refresh(new_task)

    channel = request.app.state.rabbit_channel

    try:
        message_data = {"task_id": new_task.id}
        await channel.default_exchange.publish(
            aio_pika.Message(
                body=json.dumps(message_data).encode(),
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT.value
            ),
            routing_key="tasks_queue"
        )

    except Exception as e:
        print(f"Ошибка публикации в RabbitMQ: {e}")

        new_task.status = TaskStatus.FAILED
        new_task.result = f"Broker Error: {str(e)}"

        await db.refresh(new_task)

        await db.commit() 

        raise HTTPException(
            status_code=503, 
            detail="Задача создана, но брокер недоступен. Попробуйте позже."
        )

    return new_task

@app.get("/tasks/{task_id}", response_model=TaskRead)
async def get_task_status(
    task_id: int, 
    db: AsyncSession = Depends(get_db)
):

    query = select(Task).where(Task.id == task_id)
    result = await db.execute(query)
    task = result.scalars().first()

    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    
    return task