import asyncio
import json

import aio_pika
from sqlalchemy import select

from .database import AsyncSessionLocal
from .models import Task, TaskStatus
from .config import settings


async def process_task(message: aio_pika.IncomingMessage):
    """
    Обрабатывает сообщение из очереди: меняет статусы в БД и имитирует работу.
    """
    async with message.process():
        data = json.loads(message.body.decode())
        task_id = data.get("task_id")

        print(f" [worker] Получена задача ID: {task_id}")

        async with AsyncSessionLocal() as db:
            query = select(Task).where(Task.id == task_id)
            result = await db.execute(query)
            task = result.scalars().first()

            if not task:
                print(f" [worker] Ошибка: Задача {task_id} не найдена в БД")
                return

            # Переводим в статус "В процессе"
            task.status = TaskStatus.PROCESSING
            await db.commit()
            print(f" [worker] Задача {task_id} в процессе...")

            # Имитация долгой работы
            await asyncio.sleep(3)

            # Завершаем задачу
            task.status = TaskStatus.DONE
            task.result = (
                f"Обработка завершена успешно. "
                f"Payload: {task.payload[:20]}..."
            )
            await db.commit()

            print(f" [worker] Задача {task_id} выполнена успешно")


async def main():
    """
    Основная функция воркера: подключение к RabbitMQ и запуск потребления.
    """
    connection = await aio_pika.connect_robust(str(settings.RABBITMQ_URL))

    async with connection:
        channel = await connection.channel()

        # Ограничиваем воркер: не брать больше 1 задачи за раз 
        await channel.set_qos(prefetch_count=1)

        # Объявляем ту же очередь, что и в API
        queue = await channel.declare_queue("tasks_queue", durable=True)

        print(" [*] Воркер запущен и ждет сообщения. Нажмите CTRL+C для выхода")

        await queue.consume(process_task)

        # Бесконечный цикл ожидания
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print(" [!] Воркер остановлен пользователем")