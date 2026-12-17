// =============================================================================
// СКРИПТ: Добавление Sitemap в Bing Webmaster
// Версия: 1.0.0
// Берет URL из gsc_subdomains, sitemap из gsc_sitemap_path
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
// API ЗАПРОСЫ
// =============================================================================

async function bingApiRequest(endpoint, method = 'GET', body = null, retryCount = 0) {
    const apiKey = loadBingApiKey();
    if (!apiKey) throw new Error('API-ключ Bing не найден');

    const baseUrl = 'https://ssl.bing.com/webmaster/api.svc/json';
    const url = `${baseUrl}/${endpoint}?apikey=${apiKey}`;

    const options = {
        method: method,
        headers: {
            'Content-Type': 'application/json; charset=utf-8',
            'Host': 'ssl.bing.com'
        }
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
// ДОБАВЛЕНИЕ SITEMAP
// =============================================================================

async function addSitemapViaAPI(siteUrl, sitemapPath) {
    try {
        const sitemapUrl = siteUrl.endsWith('/') ? 
            `${siteUrl}${sitemapPath.replace(/^\//, '')}` : 
            `${siteUrl}/${sitemapPath.replace(/^\//, '')}`;
        
        console.log(`   📤 Добавление sitemap: ${sitemapUrl}`);
        
        const result = await bingApiRequest('SubmitFeed', 'POST', {
    siteUrl: siteUrl,
    feedUrl: sitemapUrl  
});
        
        if (result && result.d) {
            console.log(`   ✅ Sitemap добавлен`);
            return { success: true };
        } else if (result && result.ErrorCode === 1003) {
            console.log(`   ℹ️ Sitemap уже существует`);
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
// ОСНОВНАЯ ФУНКЦИЯ
// =============================================================================

(async () => {
    console.log('='.repeat(70));
    console.log('🚀 BING: ДОБАВЛЕНИЕ SITEMAP');
    console.log('📌 Берет URL из gsc_subdomains, sitemap из gsc_sitemap_path');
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
    let sitemapPath = null;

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

        // Свой путь Bing (bing_sitemap_path). Если пуст — как раньше, путь Google (gsc_sitemap_path)
        const configuredSitemap = config.bing_sitemap_path || config.gsc_sitemap_path;
        if (configuredSitemap) {
            sitemapPath = configuredSitemap;
            console.log(`📁 Путь к Sitemap: ${sitemapPath}`);
        } else {
            console.log('⚠️ gsc_sitemap_path не найден, использую /sitemap.xml');
            sitemapPath = '/sitemap.xml';
        }
    } catch (error) {
        console.log(`❌ Ошибка чтения arr.js: ${error.message}`);
        return;
    }

    console.log();
    console.log(`⏱️  ЗАДЕРЖКА МЕЖДУ ЗАПРОСАМИ: 5 секунд`);
    console.log(`⏱️  ПРИ THROTTLE: ожидание до 5 попыток (30-150 сек)`);
    console.log();

    let stats = {
        total: sitesToAdd.length,
        added: 0,
        alreadyExists: 0,
        errors: 0
    };
    const errors = [];

    for (let i = 0; i < sitesToAdd.length; i++) {
        const url = sitesToAdd[i];
        console.log(`${'─'.repeat(70)}`);
        console.log(`🌐 [${i+1}/${sitesToAdd.length}] Сайт: ${url}`);
        console.log(`${'─'.repeat(70)}`);

        const result = await addSitemapViaAPI(url, sitemapPath);
        
        if (result.success) {
            if (result.alreadyExists) {
                stats.alreadyExists++;
            } else {
                stats.added++;
            }
        } else {
            stats.errors++;
            errors.push({ url, error: result.error });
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
    console.log(`Всего сайтов: ${stats.total}`);
    console.log(`✅ Добавлено sitemap: ${stats.added}`);
    console.log(`ℹ️ Уже существовали: ${stats.alreadyExists}`);
    console.log(`❌ Ошибок: ${stats.errors}`);

    if (errors.length > 0) {
        console.log('\n🚨 СПИСОК ОШИБОК:');
        console.log('='.repeat(40));
        errors.forEach((err, index) => {
            console.log(`${index + 1}. ${err.url}`);
            console.log(`   Ошибка: ${err.error}`);
        });
    }

    console.log('\n💡 Если нужно добавить другой sitemap:');
    console.log('   • Измените gsc_sitemap_path в arr.js');
    console.log('   • Запустите скрипт снова');

    console.log('\n' + '='.repeat(70));
    console.log('🏁 СКРИПТ ЗАВЕРШЕН!');
    console.log('='.repeat(70));
})();