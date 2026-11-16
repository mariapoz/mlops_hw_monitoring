# Подтверждения работы

| Файл | Что подтверждает |
| --- | --- |
| [scoring_model_reload.png](scoring_model_reload.png) | Дашборд скоринга и аннотация смены модели с версией и интервалом около 30 секунд |
| [writer_dashboard.png](writer_dashboard.png) | Все шесть панелей записи в БД: скорость, задержка, счётчик, подозрительные записи и распределение оценок |
| [docker_resources_full.png](docker_resources_full.png) | CPU, память, сеть, чтение и запись дисков Linux-среды Docker |
| [business_full.png](business_full.png) | Все шесть панелей бизнес-аналитики без фильтров: результаты по версии модели, TPS, плотность скоров, категории и объём выборки |
| [business_multiselect.png](business_multiselect.png) | Фильтр штата AR и одновременный выбор трёх продавцов; пересчёт TPS, плотности и объёма выборки |
| [postgres_connection_ok.png](postgres_connection_ok.png) | Успешная проверка подключения PostgreSQL к Grafana |
| [scorer_alert_firing.png](scorer_alert_firing.png) | Алерт недоступности скоринга в состоянии Firing |
| [writer_alert_firing.png](writer_alert_firing.png) | Алерт остановки записи в Firing при доступном скоринге |
| [writer_alert_recovered.png](writer_alert_recovered.png) | Оба правила в Normal после восстановления записи |
