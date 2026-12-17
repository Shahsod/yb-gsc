//   ВСЁ ЧТО НУЖНО НАХОДИТСЯ ЗДЕСЬ - ЧИТАЙТЕ И ИЩИТЕ, ТО ЧТО ВАМ НУЖНО
const contactPath = "kontakty";
const links = [
    "Пример:",
    "zdravum.ru",
    "omsk.zdravum.ru",
    "moskva.zdravum.ru",
    "novosibirsk.zdravum.ru",
    "ekaterinburg.zdravum.ru",
    "nizhniy-novgorod.zdravum.ru"
];
const city = [
    "Пример:",
    "Санкт-Петербург",
    "Омск",
    "Москва",
    "Новосибирск",
    "Екатеринбург",
    "Нижний Новгород"
];
const metricCounterId = '111111111';
const yandexSettings = {
    oauth_token: 'y0__wgBEPGP9roIGODSKSDrydvPGHLurUg1T26hsua4t1ANwwwwwwww',
    user_id: '1111111111',
    sitemap_name: '/sitemap'
};
const yandex_sites_to_delete = [
    "eleana-med.ru"
];
const gsc_subdomains = [
    "Пример:",
    "https://zdravum.ru",
    "https://omsk.zdravum.ru",
    "https://moskva.zdravum.ru",
    "https://novosibirsk.zdravum.ru",
    "https://ekaterinburg.zdravum.ru"
];
const gsc_sitemap_path = 'sitemap.xml';
const gsc_sites_to_delete = [
    "Пример:",
    "https://mytischi.trezviy-kurs.ru/",
    "https://naberezhnye-chelny.trezviy-kurs.ru/",
    "https://nadym.trezviy-kurs.ru/",
    "https://nakhodka.trezviy-kurs.ru/"
];
const bing_subdomains = [
    "https://detox24.ru/regions/moskva/",
    "https://detox24.ru/regions/spb/",
    "https://detox24.ru/regions/novosibirsk/",
    "https://detox24.ru/regions/ekaterinburg/",
    "https://detox24.ru/regions/kazan/",
    "https://detox24.ru/regions/nizhniy-novgorod/",
    "https://detox24.ru/regions/chelyabinsk/",
    "https://detox24.ru/regions/omsk/",
    "https://detox24.ru/regions/samara/",
    "https://detox24.ru/regions/rostov-na-donu/",
    "https://detox24.ru/regions/ufa/",
    "https://detox24.ru/regions/krasnoyarsk/",
    "https://detox24.ru/regions/perm/",
    "https://detox24.ru/regions/voronezh/",
    "https://detox24.ru/regions/volgograd/",
    "https://detox24.ru/regions/simferopol/"
];
const bing_sitemap_path = '/sitemap.xml';
const turboPages = [];
module.exports = { 
    links, 
    city, 
    contactPath,
    turboPages,
    yandexSettings,
    yandex_sites_to_delete,
    gsc_subdomains,
    gsc_sitemap_path,
    gsc_sites_to_delete,
    bing_subdomains,
    bing_sitemap_path,
    metricCounterId,
};
