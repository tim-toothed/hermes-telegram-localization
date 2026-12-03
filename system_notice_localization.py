"""Fail-open localization for structured model-switch and Cron notices."""

from __future__ import annotations

import re

_CONTEXT_SWITCH = re.compile(
    r"^⚠️ (?P<title>Large Context Switch Warning)\n\n"
    r"!!! LARGE CONTEXT MODEL SWITCH !!!\n\n"
    r"This session holds ~(?P<tokens>[0-9][0-9,]*) tokens of context\.\n"
    r"Switching to (?P<model>[^\n]+) makes the next reply re-read all of it uncached "
    r"\(providers key prompt caches per model\) — a one-time full-price input cost\.\n\n"
    r"Threshold: model\.switch_context_confirm_tokens \(currently (?P<threshold>[0-9][0-9,]*); "
    r"0 disables this check\)\.\nConfirm only if you intend to switch now\.$"
)

_CRON_WORKDIR_LOCK = re.compile(
    r"^⚠️ (?:Cron '(?P<job_en>[^']+)' failed|Задача Cron «(?P<job_ru>[^»]+)» завершилась ошибкой): "
    r"could not acquire the scheduler's working-directory lock — another cron job "
    r"\(a workdir writer or long-running readers\) held it too long\. "
    r"Not a provider or fallback-chain issue; stagger the holder's schedule or remove its workdir\. "
    r"Full details saved in cron output\.$"
)

_CRON_INTERRUPTED_RU = re.compile(
    r"^⚠️ Запланированная задача '(?P<job>[^']+)' была прервана, потому что Hermes "
    r"(?P<action>завершает работу|перезапускается); результата в этом запуске нет\. "
    r"Она выполнится снова по расписанию, либо запустите её сейчас командой "
    r"`?hermes cron run (?P=job)`?, когда Hermes вернётся\.$"
)

_CRON_INTERRUPTED_EN = re.compile(
    r"^⚠️ Scheduled job '(?P<job>[^']+)' was cut short because Hermes is "
    r"(?P<action>shutting down|restarting); no result this run\. It will run again on schedule, "
    r"or run it now with `hermes cron run (?P=job)` once Hermes is back\.$"
)

_DEBUG_SUPPORT_LINES = frozenset(
    {
        "Для загрузки полных журналов используйте `hermes debug share` из CLI.",
        "Для загрузки полных журналов используйте `hermes debug share --nous` из CLI.",
        "Для обращения в поддержку попросите REDD подготовить диагностические данные.",
        "Поделитесь этими ссылками с командой Hermes для получения поддержки.",
        "For full log uploads, use `hermes debug share` from the CLI.",
        "This summary has no log lines. If support needs full logs, run `hermes debug share --nous` from the CLI (private storage).",
        "Share these links with the Hermes team for support.",
    }
)


def translate_system_notice(text: str) -> str:
    """Translate known complete notices while preserving all dynamic identifiers."""
    lines = text.splitlines()
    if any(line in _DEBUG_SUPPORT_LINES for line in lines):
        kept = [line for line in lines if line not in _DEBUG_SUPPORT_LINES]
        while kept and not kept[-1]:
            kept.pop()
        return "\n".join(kept)

    interrupted = _CRON_INTERRUPTED_RU.fullmatch(text) or _CRON_INTERRUPTED_EN.fullmatch(text)
    if interrupted is not None:
        action = interrupted['action']
        state = (
            "сервис завершает работу"
            if action in {"завершает работу", "shutting down"}
            else "сервис перезапускается"
        )
        return (
            f"⚠️ Плановая задача «{interrupted['job']}» прервана: {state}. "
            "Результат этого запуска не сформирован. Задача выполнится снова по расписанию. "
            "Чтобы запустить её раньше, попросите агента сделать это после восстановления сервиса."
        )

    match = _CONTEXT_SWITCH.fullmatch(text)
    if match is not None:
        return (
            "⚠️ Предупреждение о смене модели с большим контекстом\n\n"
            f"В этом чате накоплено около {match['tokens']} токенов контекста.\n"
            f"При переключении на {match['model']} следующий ответ заново обработает весь контекст "
            "без кэша. Это приведёт к разовому расходу полной стоимости входных токенов.\n\n"
            "Предупреждение показывается от "
            f"{match['threshold']} токенов. Подтверждайте только если хотите сменить модель сейчас."
        )

    match = _CRON_WORKDIR_LOCK.fullmatch(text)
    if match is not None:
        job_name = match['job_en'] or match['job_ru']
        return (
            f"⚠️ Задача Cron «{job_name}» завершилась ошибкой: рабочий каталог слишком долго "
            "использовался другой плановой задачей. Это не связано с моделью или резервным "
            "провайдером. Попросите агента разнести задачи по времени или назначить им разные "
            "рабочие каталоги. Подробности сохранены в результатах запуска Cron."
        )

    return text
