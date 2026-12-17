"""Rebuild one-pager from the recorded metrics. Requires reportlab and DejaVu Sans."""
from pathlib import Path
import json
import os

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

HERE = Path(__file__).resolve().parent
metrics = json.loads((HERE.parent / "model/metrics.json").read_text())
speed = json.loads((HERE / "benchmark.json").read_text())
fonts = Path(os.getenv("FONT_DIR", "/usr/share/fonts/truetype/dejavu"))
for key, suffix in [("r", ""), ("b", "-Bold")]:
    pdfmetrics.registerFont(TTFont(key, str(fonts / f"DejaVuSans{suffix}.ttf")))

w, h = A4
pdf = Canvas(str(HERE / "one-pager.pdf"), pagesize=A4)
pdf.setTitle("Recheck | Оценка риска при возврате товара")
navy, green, pale, ink, grey = "#103739", "#006D5A", "#ADF1D1", "#173738", "#456366"


def box(x, y, width, height, color, radius=0):
    pdf.setFillColor(HexColor(color))
    pdf.roundRect(x, h-y-height, width, height, radius, stroke=0, fill=1)


def text(x, y, string, size=11, color=ink, bold=False):
    pdf.setFillColor(HexColor(color))
    pdf.setFont("b" if bold else "r", size)
    pdf.drawString(x, h-y, string)


def lines(x, y, strings, gap=16):
    for i, line in enumerate(strings):
        text(x, y+i*gap, line, 10.3, grey)


def percent(value):
    return f"{100 * value:.1f}".replace(".", ",") + "%"


box(0, 0, w, h, "#F9FBFA")
box(0, 0, w, 185, navy)
text(36, 36, "Recheck", 19, pale, True)
text(386, 34, "MLOps    /    Финальный проект", 9.5, "#DAF2EB")
text(35, 83, "Какие возвраты стоит", 29, "#FFFFFF", True)
text(35, 119, "проверить вручную?", 29, "#FFFFFF", True)
text(36, 151, "Сервис помогает оператору интернет-магазина выбрать заявки для проверки", 11, "#E4F6F1")
text(36, 167, "перед выплатой и показывает факторы, повысившие оценку риска.", 11, "#E4F6F1")
text(36, 217, "РЕЗУЛЬТАТ НА 4 000 ТЕСТОВЫХ ЗАЯВОК", 10, green, True)
for x, n, label in [(36, str(metrics["flagged"]), "на проверку"),
                    (215, str(metrics["hits"]), "найдено случаев фрода"),
                    (396, percent(metrics["precision"]), "точность отбора")]:
    text(x, 259, n, 28, navy, True)
    text(x, 279, label, 10.2, grey)
box(36, 302, 523, 77, "#E1F2EC", 10)
text(49, 323, "Доля фрода среди всех заявок", 9.5, ink)
text(49, 357, "Среди отобранных моделью", 9.5, ink)
for y, value in [(315,metrics["baseline_ap"]), (349,metrics["precision"])]:
    box(229, y, 246, 10, "#C6DFD6", 4)
    box(229, y, 246 * value / .4, 10, green, 4)
    text(491, y+9, percent(value), 10.3, green, True)
lines(36, 403, ["Проверка 5,4% заявок выявила 79 из 235 случаев фрода. Остались незамеченными",
                "156 случаев, а 137 добросовестных заявок попали на проверку. Решение о выплате",
                "принимает сотрудник. Сервис сам деньги не блокирует."])
text(36, 479, "Как получена оценка", 16, navy, True)
lines(36, 503, ["20 000 синтетических заявок разделены на обучение (12 000), выбор порога (4 000)",
                "и тест (4 000). Логистическая регрессия учитывает сумму, долю прошлых возвратов,",
                "возраст аккаунта, срок после доставки, число профилей и смену реквизитов.",
                "Порог 17,8% выбран по F1 на валидации. Average Precision на тесте — 0,335."])
text(36, 593, "Путь заявки", 16, navy, True)
for x, name, sub in [(36,"FastAPI","Заявка"),(170,"Redis Streams","Очередь"),(304,"Python","Скоринг"),(438,"PostgreSQL","История")]:
    box(x, 611, 120, 50, "#E7EDEB", 8)
    text(x+9, 631, name, 10.4, navy, True)
    text(x+9, 648, sub, 9.5, grey)
    if x < 438:
        text(x+121, 640, "→", 11, green)
lines(36, 685, ["Оператор сохраняет вердикт в интерфейсе. dbt регулярно обновляет почасовую",
                "витрину. Grafana показывает поток заявок, суммы и точность среди проверенных."])
box(36, 724, 523, 72, navy, 9)
rate = str(round(speed["median_per_sec"],1)).replace(".", ",")
text(51, 754, rate, 20, pale, True)
text(52, 775, "заявок в секунду", 9, "#FFFFFF")
text(190, 750, "Медиана пяти пакетов по 100 заявок на локальном стенде.", 9.4, "#FFFFFF")
text(190, 768, "Время от отправки пакета до чтения всех результатов", 9.4, "#FFFFFF")
text(190, 782, "через API. Один обработчик, без контейнеров.", 9.4, "#FFFFFF")
text(36, 821, "Учебная симуляция. Для оценки на реальных возвратах нужна проверка на данных магазина.", 9, grey)
pdf.showPage()
pdf.save()
