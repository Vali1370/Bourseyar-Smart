import React, { useState } from "react";
import {
  ActivityIndicator,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { StatusBar } from "expo-status-bar";

type BacktestMetrics = {
  initial_capital: number;
  final_equity: number;
  net_profit: number;
  total_return_percent: number;
  trade_count: number;
  win_rate_percent: number;
  profit_factor: number | string | null;
  max_drawdown_percent: number;
};

type BacktestResult = {
  strategy: string;
  data_status: string;
  provider_verified: boolean;
  metrics: BacktestMetrics;
  warning: string;
};

const formatNumber = (value: number) =>
  new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 2 }).format(value);

const Tile = ({ title, value, note }: { title: string; value: string; note: string }) => (
  <View style={styles.tile}>
    <Text style={styles.tileTitle}>{title}</Text>
    <Text style={styles.tileValue}>{value}</Text>
    <Text style={styles.note}>{note}</Text>
  </View>
);

export default function App() {
  const [apiUrl, setApiUrl] = useState("http://10.0.2.2:8000");
  const [symbol, setSymbol] = useState("فولاد");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("برای شروع، آدرس سرور و نماد را بررسی کنید.");
  const [result, setResult] = useState<BacktestResult | null>(null);

  const runHistoricalBacktest = async () => {
    const base = apiUrl.trim().replace(/\/+$/, "");
    const ticker = symbol.trim();
    if (!base || !ticker) {
      setMessage("آدرس API و نماد را وارد کنید.");
      return;
    }

    setBusy(true);
    setResult(null);
    setMessage("در حال دریافت تاریخچه نماد از منبع داده...");
    try {
      const historyResponse = await fetch(
        `${base}/api/v1/market/candles/${encodeURIComponent(ticker)}?timeframe=1d&limit=500`
      );
      const historyBody = await historyResponse.json();
      if (!historyResponse.ok) {
        throw new Error(
          typeof historyBody.detail === "string"
            ? historyBody.detail
            : "دریافت تاریخچه ناموفق بود؛ وضعیت Provider را بررسی کنید."
        );
      }
      if (!Array.isArray(historyBody.candles) || historyBody.candles.length < 60) {
        throw new Error("برای بک‌تست حداقل ۶۰ کندل روزانه معتبر لازم است.");
      }

      setMessage("تاریخچه دریافت شد؛ در حال اجرای بک‌تست...");
      const backtestResponse = await fetch(`${base}/api/v1/backtest/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          candles: historyBody.candles,
          initial_capital: 100000000,
          risk_per_trade: 0.01,
          max_position_fraction: 0.95,
          fee_bps: 0.5,
          slippage_bps: 5,
          atr_period: 14,
          stop_atr_multiple: 1.5,
          reward_risk_multiple: 2,
        }),
      });
      const backtestBody = await backtestResponse.json();
      if (!backtestResponse.ok) {
        throw new Error(
          typeof backtestBody.detail === "string"
            ? backtestBody.detail
            : "اجرای بک‌تست ناموفق بود."
        );
      }
      setResult(backtestBody as BacktestResult);
      setMessage(
        `بک‌تست ${ticker} با ${formatNumber(historyBody.candles.length)} کندل انجام شد. وضعیت داده: ${historyBody.data_status}.`
      );
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "خطای ناشناخته در ارتباط با سرور.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <StatusBar style="light" />
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.eyebrow}>BOURSEYAR SMART · نسخه آزمایشی</Text>
        <Text style={styles.heading}>بورس‌یار هوشمند</Text>
        <Text style={styles.subtitle}>مرکز پایش و تحلیل بازار سرمایه ایران</Text>

        <View style={styles.notice}>
          <Text style={styles.noticeTitle}>شفافیت داده</Text>
          <Text style={styles.noticeText}>
            نتایج فقط بر اساس داده‌ای است که سرور برمی‌گرداند. تا وقتی منبع داده و پوشش نمادها مستقل تأیید نشده‌اند، هیچ قیمت یا سیگنالی تأییدشده محسوب نمی‌شود.
          </Text>
        </View>

        <Text style={styles.section}>بک‌تست تاریخی</Text>
        <View style={styles.panel}>
          <Text style={styles.fieldLabel}>آدرس سرور API</Text>
          <TextInput
            value={apiUrl}
            onChangeText={setApiUrl}
            autoCapitalize="none"
            keyboardType="url"
            placeholder="http://192.168.1.10:8000"
            placeholderTextColor="#718198"
            style={styles.input}
            textAlign="left"
          />
          <Text style={styles.hint}>در گوشی واقعی، آدرس IP کامپیوتر در شبکه محلی را وارد کنید؛ 10.0.2.2 مخصوص شبیه‌ساز اندروید است.</Text>
          <Text style={styles.fieldLabel}>نماد بورسی</Text>
          <TextInput
            value={symbol}
            onChangeText={setSymbol}
            placeholder="مثلاً فولاد"
            placeholderTextColor="#718198"
            style={styles.input}
            textAlign="right"
          />
          <TouchableOpacity
            accessibilityRole="button"
            disabled={busy}
            onPress={runHistoricalBacktest}
            style={[styles.button, busy && styles.buttonDisabled]}
          >
            {busy ? <ActivityIndicator color="#07131d" /> : <Text style={styles.buttonText}>اجرای بک‌تست</Text>}
          </TouchableOpacity>
          <Text style={styles.statusText}>{message}</Text>
        </View>

        {result && (
          <>
            <Text style={styles.section}>گزارش عملکرد گذشته</Text>
            <View style={styles.grid}>
              <Tile title="بازده خالص" value={`${formatNumber(result.metrics.total_return_percent)}٪`} note="پس از هزینه‌های مدل‌شده" />
              <Tile title="افت سرمایه بیشینه" value={`${formatNumber(result.metrics.max_drawdown_percent)}٪`} note="بیشترین افت منحنی سرمایه" />
              <Tile title="نرخ معاملات موفق" value={`${formatNumber(result.metrics.win_rate_percent)}٪`} note={`${formatNumber(result.metrics.trade_count)} معامله بسته‌شده`} />
              <Tile title="سود خالص" value={formatNumber(result.metrics.net_profit)} note="واحد پول مطابق ورودی سرمایه" />
              <Tile title="سرمایه نهایی" value={formatNumber(result.metrics.final_equity)} note={`سرمایه آغازین: ${formatNumber(result.metrics.initial_capital)}`} />
              <Tile title="Profit Factor" value={result.metrics.profit_factor === null ? "—" : String(result.metrics.profit_factor)} note="نسبت سود ناخالص به زیان ناخالص" />
            </View>
            <View style={styles.panel}>
              <Text style={styles.panelText}>{result.strategy}</Text>
              <Text style={styles.warningText}>{result.warning}</Text>
              <Text style={styles.hint}>وضعیت: {result.data_status} · تأیید مستقل منبع: خیر</Text>
            </View>
          </>
        )}

        <Text style={styles.section}>قواعد استراتژی فعلی</Text>
        <View style={styles.panel}>
          <Text style={styles.panelText}>تقاطع صعودی EMA12 و EMA26 همراه با فیلتر RSI14 بین ۵۰ تا ۶۸؛ فقط معاملات خرید و بدون فروش استقراضی.</Text>
          <Text style={styles.panelText}>ورود در بازشدن کندل بعدی، حد ضرر و هدف بر پایه ATR، کارمزد و لغزش قابل تنظیم در API.</Text>
        </View>
        <Text style={styles.footer}>بک‌تست گذشته تضمین‌کننده عملکرد آینده نیست و توصیه خرید یا فروش محسوب نمی‌شود.</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: "#0b1220" },
  content: { padding: 22, paddingTop: 34, gap: 12 },
  eyebrow: { color: "#65d6c4", fontSize: 11, textAlign: "right", letterSpacing: 1 },
  heading: { color: "#f4f7fb", fontSize: 29, fontWeight: "800", textAlign: "right" },
  subtitle: { color: "#9eacc0", fontSize: 14, textAlign: "right", marginBottom: 10 },
  notice: { backgroundColor: "#332719", borderColor: "#8d6530", borderWidth: 1, borderRadius: 14, padding: 14 },
  noticeTitle: { color: "#ffd28a", textAlign: "right", fontWeight: "700", marginBottom: 5 },
  noticeText: { color: "#e7d3b2", textAlign: "right", lineHeight: 22 },
  section: { color: "#f4f7fb", fontSize: 18, fontWeight: "700", textAlign: "right", marginTop: 14 },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  tile: { width: "48%", flexGrow: 1, backgroundColor: "#151f30", borderRadius: 14, padding: 14, minHeight: 112 },
  tileTitle: { color: "#9eacc0", textAlign: "right", fontSize: 12 },
  tileValue: { color: "#f4f7fb", textAlign: "right", fontSize: 19, fontWeight: "700", marginTop: 12 },
  note: { color: "#8191a8", textAlign: "right", fontSize: 11, marginTop: 5 },
  panel: { backgroundColor: "#151f30", borderRadius: 14, padding: 16, gap: 12 },
  panelText: { color: "#d8e1ed", textAlign: "right", lineHeight: 23 },
  fieldLabel: { color: "#d8e1ed", textAlign: "right", fontWeight: "700" },
  input: { color: "#f4f7fb", backgroundColor: "#0b1220", borderColor: "#304158", borderWidth: 1, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 11 },
  hint: { color: "#8191a8", textAlign: "right", fontSize: 11, lineHeight: 18 },
  button: { backgroundColor: "#65d6c4", borderRadius: 11, padding: 14, alignItems: "center", justifyContent: "center", minHeight: 48 },
  buttonDisabled: { opacity: 0.55 },
  buttonText: { color: "#07131d", fontWeight: "800", fontSize: 15 },
  statusText: { color: "#b8c8da", textAlign: "right", lineHeight: 22 },
  warningText: { color: "#f0c98c", textAlign: "right", lineHeight: 22 },
  footer: { color: "#77869a", textAlign: "center", fontSize: 11, marginTop: 20, marginBottom: 24 }
});
