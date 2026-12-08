/* Bluetooth LE: annuncio, servizio GATT e invio ordinato delle notifiche. */
#include "ble.h"

#include <errno.h>
#include <string.h>

#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/uuid.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/util.h>

#include "version.h"

LOG_MODULE_REGISTER(ble, LOG_LEVEL_INF);

#define SAT_UUID(n) BT_UUID_128_ENCODE(0x7a1e0000 + (n), 0x5c3b, 0x4d6e, 0x9f10, 0x6a7b8c9d0e1f)

static const struct bt_uuid_128 svc_uuid = BT_UUID_INIT_128(SAT_UUID(1));
static const struct bt_uuid_128 audio_uuid = BT_UUID_INIT_128(SAT_UUID(2));
static const struct bt_uuid_128 ctrl_uuid = BT_UUID_INIT_128(SAT_UUID(3));

static ble_cmd_cb_t cmd_handler;

static void hello_build(uint8_t out[5])
{
	out[0] = EVT_HELLO;
	out[1] = PROTOCOL_VERSION;
	out[2] = FW_VERSION_MAJOR;
	out[3] = FW_VERSION_MINOR;
	out[4] = FW_VERSION_PATCH;
}

static ssize_t ctrl_read(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
			 uint16_t len, uint16_t offset)
{
	uint8_t hello[5];

	hello_build(hello);
	return bt_gatt_attr_read(conn, attr, buf, len, offset, hello, sizeof(hello));
}

static ssize_t ctrl_write(struct bt_conn *conn, const struct bt_gatt_attr *attr, const void *buf,
			  uint16_t len, uint16_t offset, uint8_t flags)
{
	ARG_UNUSED(conn);
	ARG_UNUSED(attr);
	ARG_UNUSED(flags);

	if (offset != 0) {
		return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
	}
	if (len > 0 && cmd_handler != NULL) {
		cmd_handler(buf, len);
	}
	return len;
}

static void hello_work_fn(struct k_work *work)
{
	uint8_t hello[5];

	ARG_UNUSED(work);
	hello_build(hello);
	ble_send_ctrl(hello, sizeof(hello));
}

static K_WORK_DELAYABLE_DEFINE(hello_work, hello_work_fn);

static void ctrl_ccc_changed(const struct bt_gatt_attr *attr, uint16_t value)
{
	ARG_UNUSED(attr);
	if (value & BT_GATT_CCC_NOTIFY) {
		k_work_schedule(&hello_work, K_MSEC(50));
	}
}

static void audio_ccc_changed(const struct bt_gatt_attr *attr, uint16_t value)
{
	ARG_UNUSED(attr);
	LOG_INF("notifiche audio %s", (value & BT_GATT_CCC_NOTIFY) ? "attive" : "spente");
}

/* attrs: 0 servizio, 1-2 audio, 3 CCC audio, 4-5 ctrl, 6 CCC ctrl */
BT_GATT_SERVICE_DEFINE(sat_svc,
	BT_GATT_PRIMARY_SERVICE(&svc_uuid),
	BT_GATT_CHARACTERISTIC(&audio_uuid.uuid, BT_GATT_CHRC_NOTIFY, BT_GATT_PERM_NONE,
			       NULL, NULL, NULL),
	BT_GATT_CCC(audio_ccc_changed, BT_GATT_PERM_READ | BT_GATT_PERM_WRITE),
	BT_GATT_CHARACTERISTIC(&ctrl_uuid.uuid,
			       BT_GATT_CHRC_READ | BT_GATT_CHRC_WRITE |
				       BT_GATT_CHRC_WRITE_WITHOUT_RESP | BT_GATT_CHRC_NOTIFY,
			       BT_GATT_PERM_READ | BT_GATT_PERM_WRITE, ctrl_read, ctrl_write,
			       NULL),
	BT_GATT_CCC(ctrl_ccc_changed, BT_GATT_PERM_READ | BT_GATT_PERM_WRITE),
);

#define AUDIO_ATTR (&sat_svc.attrs[2])
#define CTRL_ATTR  (&sat_svc.attrs[5])

/* --- annuncio ------------------------------------------------------------ */

static const struct bt_data ad[] = {
	BT_DATA_BYTES(BT_DATA_FLAGS, (BT_LE_AD_GENERAL | BT_LE_AD_NO_BREDR)),
	BT_DATA_BYTES(BT_DATA_UUID128_ALL, SAT_UUID(1)),
};

static const struct bt_data sd[] = {
	BT_DATA(BT_DATA_NAME_COMPLETE, CONFIG_BT_DEVICE_NAME, sizeof(CONFIG_BT_DEVICE_NAME) - 1),
};

static atomic_t n_conn;

static void adv_work_fn(struct k_work *work)
{
	ARG_UNUSED(work);
	if (atomic_get(&n_conn) >= CONFIG_BT_MAX_CONN) {
		return;
	}
	int err = bt_le_adv_start(BT_LE_ADV_CONN_FAST_2, ad, ARRAY_SIZE(ad), sd, ARRAY_SIZE(sd));

	if (err && err != -EALREADY) {
		LOG_WRN("annuncio non avviato (%d)", err);
	}
}

static K_WORK_DEFINE(adv_work, adv_work_fn);

static void connected(struct bt_conn *conn, uint8_t err)
{
	char addr[BT_ADDR_LE_STR_LEN];

	bt_addr_le_to_str(bt_conn_get_dst(conn), addr, sizeof(addr));
	if (err) {
		LOG_WRN("connessione da %s fallita (0x%02x)", addr, err);
		return;
	}
	atomic_inc(&n_conn);
	LOG_INF("collegato %s (%d connessioni)", addr, (int)atomic_get(&n_conn));

	/* Pacchetti lunghi. Il PHY resta a 1 Mbit/s: per 64 kbit/s di audio
	 * basta e arriva più lontano del 2M (il satellite può stare in un'altra
	 * stanza rispetto all'adattatore di Home Assistant). */
	bt_conn_le_data_len_update(conn, BT_LE_DATA_LEN_PARAM_MAX);

	k_work_submit(&adv_work);
}

static void disconnected(struct bt_conn *conn, uint8_t reason)
{
	char addr[BT_ADDR_LE_STR_LEN];

	bt_addr_le_to_str(bt_conn_get_dst(conn), addr, sizeof(addr));
	atomic_dec(&n_conn);
	LOG_INF("scollegato %s (motivo 0x%02x)", addr, reason);
}

static void recycled(void)
{
	k_work_submit(&adv_work);
}

static void le_param_updated(struct bt_conn *conn, uint16_t interval, uint16_t latency,
			     uint16_t timeout)
{
	ARG_UNUSED(conn);
	LOG_INF("parametri: intervallo %u.%02u ms, latenza %u, timeout %u ms",
		interval * 125 / 100, (interval * 125) % 100, latency, timeout * 10);
}

static void le_data_len_updated(struct bt_conn *conn, struct bt_conn_le_data_len_info *info)
{
	ARG_UNUSED(conn);
	LOG_INF("lunghezza dati: tx %u rx %u byte", info->tx_max_len, info->rx_max_len);
}

static void le_phy_updated(struct bt_conn *conn, struct bt_conn_le_phy_info *param)
{
	ARG_UNUSED(conn);
	LOG_INF("PHY: tx %u rx %u", param->tx_phy, param->rx_phy);
}

BT_CONN_CB_DEFINE(conn_callbacks) = {
	.connected = connected,
	.disconnected = disconnected,
	.recycled = recycled,
	.le_param_updated = le_param_updated,
	.le_data_len_updated = le_data_len_updated,
	.le_phy_updated = le_phy_updated,
};

static void mtu_updated(struct bt_conn *conn, uint16_t tx, uint16_t rx)
{
	ARG_UNUSED(conn);
	LOG_INF("MTU: tx %u rx %u", tx, rx);
}

static struct bt_gatt_cb gatt_callbacks = {
	.att_mtu_updated = mtu_updated,
};

/* --- coda di invio --------------------------------------------------------- */

struct tx_item {
	uint8_t is_audio;
	uint8_t len;
	uint8_t data[AUDIO_MAX_PAYLOAD];
};

K_MSGQ_DEFINE(tx_q, sizeof(struct tx_item), 48, 4);

struct notify_ctx {
	const struct bt_gatt_attr *attr;
	const uint8_t *data;
	uint16_t len;
};

static void notify_conn(struct bt_conn *conn, void *user)
{
	struct notify_ctx *ctx = user;
	struct bt_conn_info info;

	if (bt_conn_get_info(conn, &info) || info.state != BT_CONN_STATE_CONNECTED) {
		return;
	}
	if (!bt_gatt_is_subscribed(conn, ctx->attr, BT_GATT_CCC_NOTIFY)) {
		return;
	}
	uint16_t len = MIN(ctx->len, bt_gatt_get_mtu(conn) - 3);

	for (int tries = 0; tries < 200; tries++) {
		int err = bt_gatt_notify(conn, ctx->attr, ctx->data, len);

		if (err != -ENOMEM) {
			if (err) {
				LOG_DBG("notifica non inviata (%d)", err);
			}
			return;
		}
		k_sleep(K_MSEC(2));
	}
	LOG_WRN("notifica scartata: buffer pieni");
}

static void tx_thread(void *a, void *b, void *c)
{
	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	static struct tx_item item;

	for (;;) {
		k_msgq_get(&tx_q, &item, K_FOREVER);
		struct notify_ctx ctx = {
			.attr = item.is_audio ? AUDIO_ATTR : CTRL_ATTR,
			.data = item.data,
			.len = item.len,
		};

		bt_conn_foreach(BT_CONN_TYPE_LE, notify_conn, &ctx);
	}
}

K_THREAD_DEFINE(ble_tx, 2048, tx_thread, NULL, NULL, NULL, 6, 0, 0);

static int enqueue(bool audio, const uint8_t *data, size_t len)
{
	struct tx_item item;

	if (len > sizeof(item.data)) {
		return -EINVAL;
	}
	item.is_audio = audio;
	item.len = (uint8_t)len;
	memcpy(item.data, data, len);
	return k_msgq_put(&tx_q, &item, K_NO_WAIT);
}

int ble_send_ctrl(const uint8_t *data, size_t len)
{
	return enqueue(false, data, len);
}

int ble_send_audio(const uint8_t *data, size_t len)
{
	return enqueue(true, data, len);
}

/* --- stato ------------------------------------------------------------------ */

struct sub_ctx {
	bool any;
	uint16_t min_mtu;
};

static void check_sub(struct bt_conn *conn, void *user)
{
	struct sub_ctx *ctx = user;
	struct bt_conn_info info;

	if (bt_conn_get_info(conn, &info) || info.state != BT_CONN_STATE_CONNECTED) {
		return;
	}
	if (!bt_gatt_is_subscribed(conn, AUDIO_ATTR, BT_GATT_CCC_NOTIFY)) {
		return;
	}
	ctx->any = true;
	ctx->min_mtu = MIN(ctx->min_mtu, bt_gatt_get_mtu(conn));
}

bool ble_audio_ready(void)
{
	struct sub_ctx ctx = {.any = false, .min_mtu = UINT16_MAX};

	bt_conn_foreach(BT_CONN_TYPE_LE, check_sub, &ctx);
	return ctx.any;
}

size_t ble_audio_payload(void)
{
	struct sub_ctx ctx = {.any = false, .min_mtu = UINT16_MAX};

	bt_conn_foreach(BT_CONN_TYPE_LE, check_sub, &ctx);
	if (!ctx.any) {
		return 0;
	}
	size_t payload = MIN((size_t)ctx.min_mtu - 3, (size_t)AUDIO_MAX_PAYLOAD);

	return MAX(payload, (size_t)AUDIO_HEADER + 8);
}

int ble_connections(void)
{
	return (int)atomic_get(&n_conn);
}

int ble_init(ble_cmd_cb_t cb)
{
	cmd_handler = cb;

	int err = bt_enable(NULL);

	if (err) {
		LOG_ERR("bt_enable: %d", err);
		return err;
	}
	bt_gatt_cb_register(&gatt_callbacks);
	k_work_submit(&adv_work);
	LOG_INF("Bluetooth pronto, nome \"%s\"", CONFIG_BT_DEVICE_NAME);
	return 0;
}
