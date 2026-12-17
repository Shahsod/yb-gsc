// Получение OAuth-токена Яндекса через браузер для скриптов (порт 9229).
// Пользователь уже вошёл в свой аккаунт Яндекса в этом браузере и нажимает «Разрешить».
// Токен выдаётся именно этому пользователю и остаётся на его компьютере.
// Запуск: node _yandex_get_token.js <client_id>   -> печатает JSON: {"token":"..."} или {"error":"..."}

const puppeteer = require('puppeteer');

const clientId = process.argv[2];
const PORT = 9229;
const WAIT_MS = 5 * 60 * 1000;

function out(obj) {
    console.log(JSON.stringify(obj));
}

(async () => {
    if (!clientId) {
        out({ error: 'Не задан client_id приложения Яндекс OAuth' });
        process.exit(1);
    }

    let browser;
    try {
        browser = await puppeteer.connect({ browserURL: `http://localhost:${PORT}`, defaultViewport: null });
    } catch (e) {
        out({ error: `Браузер для Яндекса не запущен (порт ${PORT}). Нажмите «Открыть браузер».` });
        process.exit(1);
    }

    let page;
    try {
        page = await browser.newPage();
        await page.goto(`https://oauth.yandex.ru/authorize?response_type=token&client_id=${encodeURIComponent(clientId)}`,
            { waitUntil: 'domcontentloaded' });
        await page.bringToFront();

        const started = Date.now();
        let token = null;
        while (Date.now() - started < WAIT_MS) {
            const m = /[#&?]access_token=([^&]+)/.exec(page.url());
            if (m) { token = decodeURIComponent(m[1]); break; }
            await new Promise(r => setTimeout(r, 500));
        }

        if (!token) {
            out({ error: 'Не дождались разрешения доступа (5 минут). Попробуйте ещё раз.' });
            process.exitCode = 1;
        } else {
            out({ token });
        }
    } catch (e) {
        out({ error: `Ошибка получения токена: ${e.message}` });
        process.exitCode = 1;
    } finally {
        try { if (page) await page.close(); } catch (e) {}
        try { await browser.disconnect(); } catch (e) {}
    }
})();