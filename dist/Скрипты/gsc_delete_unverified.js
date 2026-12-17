// =============================================================================
// УДАЛЕНИЕ ПОДДОМЕНОВ ИЗ GOOGLE SEARCH CONSOLE (универсальная версия + ожидания)
// =============================================================================

const puppeteer = require('puppeteer');
const fs = require('fs');
const path = require('path');

// =============================================================================
// 1. ЗАГРУЗКА .env
// =============================================================================

function loadEnvFromArrays() {
    const envPaths = [
        path.join(__dirname, '..', 'Массивы', '.env'),
        path.join(__dirname, 'Массивы', '.env'),
        'Массивы/.env',
        path.join(process.cwd(), 'Массивы', '.env')
    ];

    let envPath = null;
    for (const p of envPaths) {
        if (fs.existsSync(p)) {
            envPath = p;
            break;
        }
    }

    if (!envPath) {
        console.log('❌ Файл .env не найден в папке Массивы!');
        return false;
    }

    console.log(`✅ Найден файл .env: ${envPath}`);
    const envContent = fs.readFileSync(envPath, 'utf8');
    const envLines = envContent.split('\n');

    for (const line of envLines) {
        const trimmed = line.trim();
        if (trimmed && !trimmed.startsWith('#')) {
            const idx = trimmed.indexOf('=');
            if (idx > 0) {
                const key = trimmed.slice(0, idx).trim();
                const value = trimmed.slice(idx + 1).trim();
                process.env[key] = value;
            }
        }
    }
    return true;
}

// =============================================================================
// 2. ЗАГРУЗКА КОНФИГА ИЗ ARR.JS
// =============================================================================

function loadConfig() {
    const arrPaths = [
        path.join(__dirname, '..', 'Скрипты', 'arr.js'),
        path.join(__dirname, 'Скрипты', 'arr.js'),
        'Массивы/arr.js',
        path.join(process.cwd(), 'Скрипты', 'arr.js')
    ];

    let arrPath = null;
    for (const p of arrPaths) {
        if (fs.existsSync(p)) {
            arrPath = p;
            break;
        }
    }

    if (!arrPath) {
        console.log('❌ Файл arr.js не найден!');
        return { sitesToDelete: [], mainResource: '' };
    }

    delete require.cache[require.resolve(arrPath)];
    const config = require(arrPath);

    const sitesToDelete = (config.gsc_sites_to_delete && Array.isArray(config.gsc_sites_to_delete))
        ? config.gsc_sites_to_delete
        : [];

    const mainResource = config.gsc_main_resource
        || process.env.GSC_MAIN_RESOURCE
        || '';

    console.log(`✅ Загружено ${sitesToDelete.length} сайтов для удаления`);
    if (mainResource) console.log(`📍 Якорный ресурс: ${mainResource}`);
    else console.log('📍 Якорный ресурс не задан — открою GSC без привязки к ресурсу');

    return { sitesToDelete, mainResource };
}

// =============================================================================
// 3. НОРМАЛИЗАЦИЯ URL
// =============================================================================

function normalizeUrl(url) {
    let normalized = url.trim();
    if (normalized.endsWith('/')) normalized = normalized.slice(0, -1);
    normalized = normalized.replace('https://www.', 'https://');
    return normalized;
}

// =============================================================================
// 4. ОТКРЫТИЕ СПИСКА РЕСУРСОВ
// =============================================================================

async function openResourceList(page) {
    try {
        const clicked = await page.evaluate(() => {
            const combo = document.querySelector('#resource-selector-container [role="combobox"]')
                || document.querySelector('#resource-selector-container input.Ax4B8')
                || document.querySelector('#resource-selector-container input:not([disabled])');
            if (combo) {
                combo.focus();
                combo.click();
                const parent = combo.closest('.rFrNMe') || combo.parentElement;
                if (parent) parent.click();
                return true;
            }
            return false;
        });

        if (!clicked) {
            const inputHandle = await page.$('#resource-selector-container input:not([disabled])');
            if (inputHandle) {
                const box = await inputHandle.boundingBox();
                if (box) {
                    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
                }
            }
        }

        await page.waitForSelector('[role="listbox"] [role="option"]', { timeout: 15000 });
        return true;
    } catch (err) {
        return false;
    }
}

// =============================================================================
// 5. КЛИК ПО ВИДИМОЙ КНОПКЕ ПО ТЕКСТУ
// =============================================================================

async function clickButtonByText(page, text) {
    try {
        const result = await page.evaluate((searchText) => {
            const elements = document.querySelectorAll('button, [role="button"]');
            for (const el of elements) {
                const style = window.getComputedStyle(el);
                if (style.display === 'none' || style.visibility === 'hidden' || el.offsetParent === null) continue;

                if (el.textContent && el.textContent.trim() === searchText) {
                    el.click();
                    return true;
                }
            }
            return false;
        }, text);
        return result;
    } catch (err) {
        return false;
    }
}

// =============================================================================
// 6. ВЫБОР ДОМЕНА ИЗ СПИСКА
// =============================================================================

async function selectDomain(page, domainUrl) {
    try {
        const targetClean = domainUrl.replace(/\/$/, '');
        const found = await page.evaluate((target) => {
            const items = document.querySelectorAll('[role="listbox"] [role="option"], [role="option"]');
            for (const item of items) {
                const label = item.getAttribute('aria-label')
                    || item.querySelector('.utePyc')?.textContent
                    || item.getAttribute('data-resourceid');
                if (label && label.includes(target)) {
                    item.click();
                    return true;
                }
            }
            return false;
        }, targetClean);
        return found;
    } catch (err) {
        return false;
    }
}

// =============================================================================
// 7. ОЖИДАНИЕ КНОПКИ С РЕТРАЯМИ
// =============================================================================

async function waitAndClickButton(page, text, timeoutMs = 30000, intervalMs = 1000) {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
        const clicked = await clickButtonByText(page, text);
        if (clicked) return true;
        await new Promise(resolve => setTimeout(resolve, intervalMs));
    }
    return false;
}

// =============================================================================
// 8. ОСНОВНАЯ ФУНКЦИЯ
// =============================================================================

async function main() {
    console.log('='.repeat(70));
    console.log('🗑️  УДАЛЕНИЕ ПОДДОМЕНОВ ИЗ GOOGLE SEARCH CONSOLE');
    console.log('='.repeat(70) + '\n');

    if (!loadEnvFromArrays()) {
        console.log('❌ Не удалось загрузить .env');
        return;
    }

    const { sitesToDelete, mainResource } = loadConfig();
    if (sitesToDelete.length === 0) {
        console.log('❌ Нет сайтов для удаления!');
        return;
    }

    const browserURL = 'http://localhost:9227';
    console.log(`🔌 Подключаюсь к браузеру на порту 9227...`);

    let browser;
    try {
        browser = await puppeteer.connect({
            browserURL: browserURL,
            defaultViewport: null
        });
        console.log('✅ Подключение к браузеру установлено\n');
    } catch (error) {
        console.log(`❌ Ошибка подключения: ${error.message}`);
        console.log('   🔧 Решение: Нажмите кнопку "Google (порт 9227)" в лаунчере');
        return;
    }

    const pages = await browser.pages();
    let page = pages[0] || await browser.newPage();
    page.setDefaultTimeout(30000);
    page.setDefaultNavigationTimeout(60000);

    try {
        const gscUrl = mainResource
            ? `https://search.google.com/search-console?hl=ru&resource_id=${encodeURIComponent(mainResource)}`
            : 'https://search.google.com/search-console?hl=ru';

        console.log(`🔗 Открываю: ${gscUrl}`);
        await page.goto(gscUrl, { waitUntil: 'networkidle2' });
        console.log('✅ Страница загружена');

        console.log('🔍 Жду загрузки интерфейса...');
        await page.waitForSelector('#resource-selector-container', { timeout: 60000 });
        console.log('✅ Контейнер загружен');

        console.log('🖱️ Открываю список ресурсов...');
        let opened = await openResourceList(page);

        if (!opened) {
            console.log('⚠️ Список не открылся — пробую общий вход GSC...');
            await page.goto('https://search.google.com/search-console?hl=ru', { waitUntil: 'networkidle2' });
            await page.waitForSelector('#resource-selector-container', { timeout: 60000 });
            opened = await openResourceList(page);
        }

        if (!opened) {
            console.log('❌ Не удалось открыть список ресурсов');
            return;
        }
        console.log('✅ Список открыт');

        console.log('📋 Получаю список поддоменов...');
        const gscDomains = await page.evaluate(() => {
            const items = document.querySelectorAll('[role="listbox"] [role="option"], [role="option"]');
            const result = [];
            for (const item of items) {
                const label = item.getAttribute('aria-label')
                    || item.querySelector('.utePyc')?.textContent
                    || item.getAttribute('data-resourceid');
                if (label && label.startsWith('https://')) {
                    result.push(label);
                }
            }
            return result;
        });

        console.log(`📊 Найдено поддоменов: ${gscDomains.length}`);

        const gscDomainsNormalized = gscDomains.map(normalizeUrl);
        const sitesToDeleteNormalized = sitesToDelete.map(s => normalizeUrl(s));
        const toDelete = sitesToDeleteNormalized.filter(s => gscDomainsNormalized.includes(s));
        const notFound = sitesToDeleteNormalized.filter(s => !gscDomainsNormalized.includes(s));

        console.log(`\n🗑️  Найдено для удаления: ${toDelete.length} из ${sitesToDelete.length}`);

        if (notFound.length > 0) {
            console.log('\n⚠️ НЕ найдены в GSC:');
            notFound.slice(0, 10).forEach(s => console.log(`   ${s}`));
            if (notFound.length > 10) console.log(`   ... и еще ${notFound.length - 10}`);
        }

        if (toDelete.length === 0) {
            console.log('✅ Нет сайтов для удаления');
            await new Promise(resolve => setTimeout(resolve, 3000));
            await browser.disconnect();
            return;
        }

        console.log('\n📋 БУДУТ УДАЛЕНЫ:');
        toDelete.forEach((url, idx) => console.log(`   ${idx + 1}. ${url}`));

        let successCount = 0;
        let errorCount = 0;
        const errorList = [];

        for (let i = 0; i < toDelete.length; i++) {
            const siteUrl = toDelete[i];
            console.log(`\n${i + 1}/${toDelete.length}: Удаляю ${siteUrl}`);

            try {
                await page.keyboard.press('Escape');
                await new Promise(resolve => setTimeout(resolve, 1000));

                console.log('   🔄 Открываю список...');
                const openedNow = await openResourceList(page);
                if (!openedNow) {
                    console.log('   ❌ Не удалось открыть список');
                    errorCount++;
                    errorList.push(siteUrl);
                    continue;
                }

                console.log('   🔍 Ищу домен в списке...');
                const found = await selectDomain(page, siteUrl);
                if (!found) {
                    console.log(`   ⚠️ Не найден в списке`);
                    errorCount++;
                    errorList.push(siteUrl);
                    await page.keyboard.press('Escape');
                    await new Promise(resolve => setTimeout(resolve, 1000));
                    continue;
                }

                console.log('   ✅ Домен выбран');

                // Если после выбора открылась новая вкладка — переключаемся на неё
                await new Promise(resolve => setTimeout(resolve, 1000));
                const currentPages = await browser.pages();
                if (currentPages.length > pages.length) {
                    page = currentPages[currentPages.length - 1];
                }

                console.log('   ⏳ Жду загрузки страницы ресурса и кнопки "Удалить ресурс"...');
                const deleteClicked = await waitAndClickButton(page, 'Удалить ресурс', 30000, 1000);

                if (!deleteClicked) {
                    console.log('   ❌ Кнопка "Удалить ресурс" не найдена (ждали 30 сек)');
                    errorCount++;
                    errorList.push(siteUrl);
                    await page.keyboard.press('Escape');
                    await new Promise(resolve => setTimeout(resolve, 1000));
                    continue;
                }

                console.log('   ✅ Нажата кнопка "Удалить ресурс"');

                console.log('   ⏳ Жду кнопку подтверждения "Удалить"...');
                const confirmClicked = await waitAndClickButton(page, 'Удалить', 15000, 500);

                if (!confirmClicked) {
                    console.log('   ❌ Кнопка "Удалить" не найдена (ждали 15 сек)');
                    errorCount++;
                    errorList.push(siteUrl);
                    await page.keyboard.press('Escape');
                    await new Promise(resolve => setTimeout(resolve, 1000));
                    continue;
                }

                console.log(`   ✅ Удален`);
                successCount++;
                await new Promise(resolve => setTimeout(resolve, 3000));

            } catch (err) {
                console.log(`   ❌ Ошибка: ${err.message}`);
                errorCount++;
                errorList.push(siteUrl);
                try {
                    await page.keyboard.press('Escape');
                    await new Promise(resolve => setTimeout(resolve, 1000));
                } catch (e) {}
            }
        }

        console.log('\n' + '='.repeat(70));
        console.log('📊 ИТОГИ:');
        console.log(`✅ Успешно удалено: ${successCount}`);
        console.log(`❌ Ошибок: ${errorCount}`);
        console.log(`📋 Всего: ${toDelete.length}`);

        if (errorList.length > 0) {
            console.log('\n🔴 ОШИБКИ:');
            errorList.forEach(url => console.log(`   ${url}`));
        }
        console.log('='.repeat(70));

        await new Promise(resolve => setTimeout(resolve, 3000));

    } catch (err) {
        console.error('❌ ОШИБКА:', err.message);
    } finally {
        await browser.disconnect();
        console.log('🔄 Отключено от браузера');
    }
}

// =============================================================================
// 9. ЗАПУСК
// =============================================================================

main().catch(err => {
    console.error('❌ ОШИБКА:', err.message);
});