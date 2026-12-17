"""Пересборка небольшой витрины через минуту после завершения предыдущего запуска."""
import subprocess
import time

while True:
    status = subprocess.run(["dbt", "run", "--profiles-dir", ".", "--no-version-check"])
    if status.returncode:
        print("Ошибка dbt. Следующая попытка через 60 секунд", flush=True)
    time.sleep(60)
