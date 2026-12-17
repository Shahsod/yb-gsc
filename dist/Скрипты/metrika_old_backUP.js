const { metricCounterId } = require('./arr');
const puppeteer = require('puppeteer');

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const BTN = {
    bind: 'Привязать к Вебмастеру',
    cancel: 'Отменить',
    repeat: 'Отправить запрос ещё раз',
    unbind: 'Отвязать',
};

// Текущее состояние элемента с индексом i
async function getState(iframe, i) {
    return iframe.evaluate((i) => {
        const item = document.querySelectorAll('.counter-mirrors-list-item')[i];
        if (!item) return null;
        const label = item.querySelector('.webmaster-status__label');
        const buttons = [...item.querySelectorAll('button.webmaster-status__action .button__text')]
            .map((b) => b.textContent.trim());
        const input = item.querySelector('input.input__control');
        return {
            domain: input ? input.value : 'неизвестно',
            label: label ? label.textContent.trim() : '',
            buttons,
        };
    }, i);
}

// Подсветка текущего поддомена (видно, что делает скрипт)
async function highlight(iframe, i, color, scroll = false) {
    return iframe.evaluate((i, color, scroll) => {
        const item = document.querySelectorAll('.counter-mirrors-list-item')[i];
        if (!item) return;
        if (scroll) item.scrollIntoView({ block: 'center' });
        item.style.outline = `3px solid ${color}`;
        item.style.background = color === '#ffcc00' ? 'rgba(255,204,0,0.12)' : 'transparent';
    }, i, color, scroll);
}

// Клик по кнопке с нужным текстом внутри элемента i
async function clickBtn(iframe, i, text) {
    return iframe.evaluate((i, text) => {
        const item = document.querySelectorAll('.counter-mirrors-list-item')[i];
        if (!item) return false;
        const span = [...item.querySelectorAll('button.webmaster-status__action .button__text')]
            .find((b) => b.textContent.trim() === text);
        const btn = span && span.closest('button');
        if (!btn) return false;
        btn.scrollIntoView({ block: 'center' });
        btn.click();
        return true;
    }, i, text);
}

// Ждем появления кнопки с текстом в элементе i
async function waitBtn(iframe, i, text, timeout = 1000) {
    try {
        await iframe.waitForFunction((i, text) => {
            const item = document.querySelectorAll('.counter-mirrors-list-item')[i];
            if (!item) return false;
            return [...item.querySelectorAll('button.webmaster-status__action .button__text')]
                .some((b) => b.textContent.trim() === text);
        }, { timeout, polling: 200 }, i, text);
        return true;
    } catch {
        return false;
    }
}

// 1 секунда ожидания + перепроверка (всего 2 попытки по 1 сек)
async function waitBtnRetry(iframe, i, text, tries = 2) {
    for (let t = 0; t < tries; t++) {
        if (await waitBtn(iframe, i, text, 1000)) return true;
    }
    return false;
}

// Обработка одного поддомена. Возвращает { ok, reason }
async function processItem(iframe, i) {
    let cancelled = false;
    let repeated = false;
    let bindClicked = false;

    for (let step = 0; step < 8; step++) {
        const s = await getState(iframe, i);
        if (!s) return { ok: false, reason: 'элемент не найден' };

        // Уже привязан
        if (s.buttons.includes(BTN.unbind)) return { ok: true };

        // 1) Обычная привязка
        if (s.buttons.includes(BTN.bind)) {
            if (bindClicked) return { ok: false, reason: 'после клика кнопка "Привязать" осталась (2 проверки)' };
            await clickBtn(iframe, i, BTN.bind);
            bindClicked = true;
            await sleep(1000);
            continue;
        }

        // 2) Ждет подтверждения -> Отменить -> Отправить запрос ещё раз
        if (s.buttons.includes(BTN.cancel) && s.label.includes('Ждет подтверждения в Вебмастере')) {
            if (cancelled) return { ok: false, reason: 'снова "Ждет подтверждения" после повтора' };
            await clickBtn(iframe, i, BTN.cancel);
            cancelled = true;
            if (!(await waitBtnRetry(iframe, i, BTN.repeat))) {
                return { ok: false, reason: 'искал "Отправить запрос ещё раз" — не нашел (2 проверки)' };
            }
            continue;
        }

        // 3) Не подтвержден -> Отправить запрос ещё раз
        if (s.buttons.includes(BTN.repeat)) {
            if (repeated) return { ok: false, reason: 'после повтора: Не подтвержден в Вебмастере' };
            await clickBtn(iframe, i, BTN.repeat);
            repeated = true;
            if (!(await waitBtnRetry(iframe, i, BTN.unbind))) {
                return { ok: false, reason: 'после повтора искал "Отвязать" — не нашел (2 проверки), Не подтвержден' };
            }
            continue;
        }

        await sleep(1000); // неизвестное состояние, ждем и перепроверяем
    }
    return { ok: false, reason: 'не удалось определить итоговое состояние' };
}

(async () => {
    const browserURL = 'http://localhost:9229';
    const browser = await puppeteer.connect({ browserURL });
    const page = await browser.newPage();
    await page.setViewport({ width: 1920, height: 1080 });

    console.log('🚀 ПРИВЯЗКА ПОДДОМЕНОВ К ЯНДЕКС.МЕТРИКЕ');
    console.log(`🔢 ID счетчика: ${metricCounterId}`);
    console.log('='.repeat(50));

    const successList = [];
    const failedList = [];
    const skippedList = [];

    try {
        const url = `https://metrika.yandex.ru/settings?tab=common&id=${metricCounterId}`;
        console.log('\n🌐 Открываю страницу настроек...');
        await page.goto(url, { waitUntil: 'networkidle2', timeout: 60000 });
        await sleep(5000);

        const iframeElement = await page.$('iframe.iframe-integration__iframe');
        if (!iframeElement) {
            console.log('❌ Не удалось найти iframe');
            await browser.disconnect();
            return;
        }
        const iframe = await iframeElement.contentFrame();
        await iframe.waitForSelector('.counter-edit__form', { timeout: 15000 }).catch(() => {});

        // Прокрутка, чтобы подгрузить весь список
        await iframe.evaluate(async () => {
            await new Promise((resolve) => {
                let total = 0;
                const timer = setInterval(() => {
                    window.scrollBy(0, 300);
                    total += 300;
                    if (total >= document.body.scrollHeight) {
                        clearInterval(timer);
                        resolve();
                    }
                }, 200);
            });
        });
        await iframe.evaluate(() => window.scrollTo(0, 0));
        await sleep(2000);

        const total = await iframe.evaluate(
            () => document.querySelectorAll('.counter-mirrors-list-item').length
        );
        console.log(`\n🔍 Найдено поддоменов: ${total}`);

        for (let i = 0; i < total; i++) {
            const before = await getState(iframe, i);
            const domain = before ? before.domain : 'неизвестно';

            await highlight(iframe, i, '#ffcc00', true);

            // Уже привязан — пропускаем
            if (before && before.buttons.includes(BTN.unbind)) {
                await highlight(iframe, i, '#9aa0a6');
                skippedList.push(domain);
                console.log(`   ⏭️ ${i + 1}/${total} ${domain} — уже привязан`);
                continue;
            }

            try {
                const res = await processItem(iframe, i);
                await highlight(iframe, i, res.ok ? '#34a853' : '#ea4335');
                if (res.ok) {
                    successList.push(domain);
                    console.log(`   ✅ ${i + 1}/${total} ${domain} — привязан`);
                } else {
                    failedList.push({ domain, error: res.reason });
                    console.log(`   ❌ ${i + 1}/${total} ${domain} — ${res.reason}`);
                }
            } catch (err) {
                failedList.push({ domain, error: err.message });
                console.log(`   ⚠️ ${i + 1}/${total} ${domain} — ошибка: ${err.message}`);
            }
        }

        console.log('\n' + '='.repeat(60));
        console.log('📊 ФИНАЛЬНЫЙ ОТЧЕТ');
        console.log('='.repeat(60));
        console.log(`\n✅ Привязано: ${successList.length}`);
        successList.forEach((d, i) => console.log(`   ${i + 1}. ${d}`));
        console.log(`\n⏭️ Уже были привязаны: ${skippedList.length}`);
        console.log(`\n❌ Не удалось (${failedList.length}):`);
        if (failedList.length) {
            failedList.forEach((it, i) => console.log(`   ${i + 1}. ${it.domain} — ${it.error}`));
        } else {
            console.log('   Нет');
        }
        console.log('\n🏁 Скрипт завершен!');
    } catch (error) {
        console.log(`\n❌ Критическая ошибка: ${error.message}`);
    }

    await browser.disconnect();
})();