// =============================================================================
// СКРИПТ: Добавление и верификация в Bing Webmaster (ЧЕРЕЗ API)
// Версия: 3.0.0
// Описание: Использует API для добавления и подтверждения прав.
//           Браузер больше не нужен.
// =============================================================================

const fs = require('fs');
const path = require('path');

const ARR_JS_PATH = path.join(__dirname, '..', 'Скрипты', 'arr.js');

// =============================================================================
// ЗАГРУЗКА API-КЛЮЧА
// =============================================================================

function loadBingApiKey() {
    try {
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
            console.error('❌ Файл .env не найден в папке Массивы!');
            return null;
        }

        const envContent = fs.readFileSync(envPath, 'utf8');
        const lines = envContent.split('\n');

        for (const line of lines) {
            const trimmed = line.trim();
            if (trimmed && !trimmed.startsWith('#')) {
                const [key, value] = trimmed.split('=');
                if (key && value) {
                    if (key.trim() === 'BING_API_KEY') {
                        return value.trim();
                    }
                }
            }
        }

        console.error('❌ BING_API_KEY не найден в .env файле!');
        return null;
    } catch (error) {
        console.error(`❌ Ошибка чтения .env: ${error.message}`);
        return null;
    }
}

// =============================================================================
// ЗАДЕРЖКА
// =============================================================================

const delay = (ms) => new Promise(resolve => setTimeout(resolve, ms));

// =============================================================================
// УНИВЕРСАЛЬНЫЙ API ЗАПРОС
// =============================================================================

async function bingApiRequest(endpoint, method = 'GET', body = null, retryCount = 0) {
    const apiKey = loadBingApiKey();
    if (!apiKey) throw new Error('API-ключ Bing не найден');

    const baseUrl = 'https://ssl.bing.com/webmaster/api.svc/json';
    const url = `${baseUrl}/${endpoint}?apikey=${apiKey}`;

    const options = {
        method: method,
        headers: { 'Content-Type': 'application/json; charset=utf-8' }
    };

    if (body) {
        options.body = JSON.stringify(body);
    }

    try {
        const response = await fetch(url, options);
        const data = await response.json();

        if (data && data.ErrorCode === 4 && data.Message && data.Message.includes('ThrottleUser')) {
            if (retryCount < 5) {
                const waitTime = 30000 * (retryCount + 1);
                console.log(`   ⏳ Лимит запросов, ждем ${waitTime/1000} сек... (попытка ${retryCount + 1}/5)`);
                await delay(waitTime);
                return bingApiRequest(endpoint, method, body, retryCount + 1);
            }
            throw new Error('ThrottleUser - превышен лимит запросов');
        }

        return data;
    } catch (error) {
        if (error.message.includes('ThrottleUser')) throw error;
        throw new Error(`API ошибка: ${error.message}`);
    }
}

// =============================================================================
// ДОБАВЛЕНИЕ САЙТА (AddSite)
// =============================================================================

async function addSiteViaAPI(siteUrl) {
    try {
        console.log(`   📤 Добавление: ${siteUrl}`);
        const result = await bingApiRequest('AddSite', 'POST', { siteUrl });

        if (result && result.d) {
            console.log(`   ✅ Успешно добавлен`);
            return { success: true, alreadyExists: false };
        } else if (result && result.ErrorCode === 1003) {
            console.log(`   ℹ️ Сайт уже существует`);
            return { success: true, alreadyExists: true };
        } else if (result && result.ErrorCode) {
            throw new Error(`Bing API ошибка: ${result.ErrorCode} - ${result.Message}`);
        }
        return { success: true };
    } catch (error) {
        console.log(`   ❌ Ошибка: ${error.message}`);
        return { success: false, error: error.message };
    }
}

// =============================================================================
// ВЕРИФИКАЦИЯ САЙТА (VerifySite)
// =============================================================================

async function verifySiteViaAPI(siteUrl) {
    try {
        console.log(`   🔑 Верификация: ${siteUrl}`);
        // Этот вызов API подтверждает права на сайт
        const result = await bingApiRequest('VerifySite', 'POST', { siteUrl });
        
        // Ожидаемый ответ: { "d": true } или { "d": false }
        if (result && result.d === true) {
            console.log(`   ✅ Права подтверждены!`);
            return { success: true };
        } else if (result && result.d === false) {
            console.log(`   ❌ Не удалось подтвердить права. Возможно, meta-тег не найден.`);
            return { success: false, message: 'Meta-тег не найден' };
        } else {
            throw new Error('Неизвестный ответ от Bing API');
        }
    } catch (error) {
        console.log(`   ❌ Ошибка верификации: ${error.message}`);
        return { success: false, error: error.message };
    }
}

// =============================================================================
// ОСНОВНАЯ ФУНКЦИЯ
// =============================================================================

(async () => {
    console.log('='.repeat(70));
    console.log('🚀 BING: ДОБАВЛЕНИЕ + ВЕРИФИКАЦИЯ (ЧЕРЕЗ API)');
    console.log('📌 Берет URL из массива gsc_subdomains');
    console.log('🔑 Использует API для добавления И подтверждения прав');
    console.log('='.repeat(70));
    console.log();

    const apiKey = loadBingApiKey();
    if (!apiKey) {
        console.log('❌ НЕОБХОДИМ API-КЛЮЧ BING!');
        console.log('💡 Добавьте в .env: BING_API_KEY=ваш_ключ');
        return;
    }
    console.log('✅ API-ключ загружен');

    let sitesToAdd = [];

    try {
        delete require.cache[require.resolve(ARR_JS_PATH)];
        const config = require(ARR_JS_PATH);

        // Свой список Bing (bing_subdomains). Если он пуст — как раньше, берётся список Google (gsc_subdomains)
        const bingList = (Array.isArray(config.bing_subdomains) && config.bing_subdomains.length > 0)
            ? config.bing_subdomains : null;
        const sourceList = bingList || config.gsc_subdomains;
        const sourceName = bingList ? 'bing_subdomains' : 'gsc_subdomains';

        if (sourceList && Array.isArray(sourceList)) {
            sitesToAdd = sourceList;
            console.log(`✅ Загружено ${sitesToAdd.length} URL из ${sourceName}`);
        } else {
            console.log('⚠️ Массив gsc_subdomains не найден или пуст');
            return;
        }
    } catch (error) {
        console.log(`❌ Ошибка чтения arr.js: ${error.message}`);
        return;
    }

    console.log();
    console.log(`⏱️  ЗАДЕРЖКА МЕЖДУ ЗАПРОСАМИ: 5 секунд`);
    console.log();

    let stats = {
        total: sitesToAdd.length,
        added: 0,
        alreadyExists: 0,
        verified: 0,
        notVerified: 0,
        errors: 0
    };
    const errors = [];
    const notVerifiedList = [];

    for (let i = 0; i < sitesToAdd.length; i++) {
        const url = sitesToAdd[i];
        console.log(`${'─'.repeat(70)}`);
        console.log(`🌐 [${i+1}/${sitesToAdd.length}] Обработка: ${url}`);
        console.log(`${'─'.repeat(70)}`);

        // ШАГ 1: Добавление сайта
        const addResult = await addSiteViaAPI(url);

        if (addResult.success) {
            if (addResult.alreadyExists) {
                stats.alreadyExists++;
            } else {
                stats.added++;
            }

            // ШАГ 2: Верификация сайта
            const verifyResult = await verifySiteViaAPI(url);
            if (verifyResult.success) {
                stats.verified++;
            } else {
                stats.notVerified++;
                notVerifiedList.push(url);
            }
        } else {
            stats.errors++;
            errors.push({ url, error: addResult.error });
            await delay(5000);
            continue;
        }

        console.log(`   📊 Прогресс: ${i+1}/${sitesToAdd.length}`);

        if (i < sitesToAdd.length - 1) {
            console.log(`   ⏳ Пауза 5 секунд перед следующим запросом...`);
            await delay(5000);
        }
        console.log();
    }

    console.log('='.repeat(70));
    console.log('📊 ИТОГОВЫЙ ОТЧЕТ');
    console.log('='.repeat(70));

    console.log(`\n📈 СТАТИСТИКА:`);
    console.log(`Всего URL: ${stats.total}`);
    console.log(`✅ Добавлено через API: ${stats.added}`);
    console.log(`ℹ️ Уже существовали: ${stats.alreadyExists}`);
    console.log(`🔍 Верифицировано через API: ${stats.verified}`);
    console.log(`⚠️ НЕ верифицировано: ${stats.notVerified}`);
    console.log(`❌ Ошибок: ${stats.errors}`);

    if (notVerifiedList.length > 0) {
        console.log('\n⚠️ СПИСОК САЙТОВ, КОТОРЫЕ НЕ УДАЛОСЬ ВЕРИФИЦИРОВАТЬ:');
        console.log('='.repeat(40));
        notVerifiedList.forEach((url, index) => {
            console.log(`${index + 1}. ${url}`);
        });
        console.log('\n💡 КАК ВЕРИФИЦИРОВАТЬ:');
        console.log('   1. Добавьте на сайт meta-тег:');
        console.log('      <meta name="msvalidate.01" content="ВАШ_КОД_ВЕРИФИКАЦИИ" />');
        console.log('   2. Получите код в Bing Webmaster Tools');
        console.log('   3. После добавления meta-тега запустите скрипт снова');
    }

    if (errors.length > 0) {
        console.log('\n🚨 СПИСОК ОШИБОК:');
        console.log('='.repeat(40));
        errors.forEach((err, index) => {
            console.log(`${index + 1}. ${err.url}`);
            console.log(`   Ошибка: ${err.error}`);
        });
    }

    console.log('\n💡 ДАЛЕЕ:');
    console.log('   • Запустите скрипт "bing_sitemap.js" для добавления sitemap');

    console.log('\n' + '='.repeat(70));
    console.log('🏁 СКРИПТ ЗАВЕРШЕН!');
    console.log('='.repeat(70));
})();