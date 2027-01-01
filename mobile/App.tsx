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
type StrategyComparison = { strategy_id: string; strategy: string; metrics: BacktestMetrics };

type SensitivityScenario = {
  id: string;
  label: string;
  fee_bps_per_side: number;
  slippage_bps_per_side: number;
  metrics: BacktestMetrics;
  comparison_to_base: {
    reference_scenario_id: string;
    net_profit_delta: number;
    return_delta_percentage_points: number;
    max_drawdown_delta_percentage_points: number;
  };
};
type SensitivityResult = {
  provider_verified: boolean;
  strategy_id: string;
  base_scenario_id: string;
  scenarios: SensitivityScenario[];
  liquidity_impact: { status: string; reason: string };
  assumption_note: string;
  warning: string;
};

type WalkForwardFold = {
  fold: number;
  selected_strategy: string | null;
  status: string;
  training_regime?: "bullish" | "bearish" | "sideways";
  training_metrics?: { total_return_percent: number; max_drawdown_percent: number };
  out_of_sample_metrics?: { total_return_percent: number; max_drawdown_percent: number; trade_count: number; win_rate_percent: number };
};
type WalkForwardResult = {
  data_status: string;
  provider_verified: boolean;
  evaluated_fold_count: number;
  skipped_fold_count: number;
  metrics: {
    total_return_percent: number;
    max_drawdown_percent: number;
    trade_count: number;
    win_rate_percent: number;
    final_equity: number;
    positive_fold_count: number;
    positive_fold_rate_percent: number;
    average_fold_return_percent: number;
    best_fold_return_percent: number;
    worst_fold_return_percent: number;
    strategy_selection_counts: Record<string, number>;
    training_regime_performance: Record<string, {
      fold_count: number;
      positive_fold_count: number;
      positive_fold_rate_percent: number;
      average_test_return_percent: number;
      compounded_test_return_percent: number;
      average_test_drawdown_percent: number;
    }>;
  };
  folds: WalkForwardFold[];
  equity_curve: { timestamp: string; equity: number; fold: number }[];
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
  const [comparison, setComparison] = useState<StrategyComparison[]>([]);
  const [trainBars, setTrainBars] = useState("120");
  const [testBars, setTestBars] = useState("90");
  const [walkForward, setWalkForward] = useState<WalkForwardResult | null>(null);
  const [selectedFold, setSelectedFold] = useState<number | null>(null);
  const [sensitivity, setSensitivity] = useState<SensitivityResult | null>(null);


  const runStrategyComparison = async () => {
    let base = apiUrl.trim();
    while (base.endsWith("/")) base = base.slice(0, -1);
    const ticker = symbol.trim();
    if (!base || !ticker) { setMessage("آدرس API و نماد را وارد کنید."); return; }
    setBusy(true);
    setComparison([]);
    setMessage("در حال دریافت تاریخچه برای مقایسه سه استراتژی...");
    try {
      const historyResponse = await fetch(`${base}/api/v1/market/candles/${encodeURIComponent(ticker)}?timeframe=1d&limit=500`);
      const historyBody = await historyResponse.json();
      if (!historyResponse.ok) throw new Error(typeof historyBody.detail === "string" ? historyBody.detail : "دریافت تاریخچه ناموفق بود.");
      if (!Array.isArray(historyBody.candles) || historyBody.candles.length < 60) throw new Error("برای مقایسه حداقل ۶۰ کندل روزانه معتبر لازم است.");
      const response = await fetch(`${base}/api/v1/backtest/compare`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ candles: historyBody.candles, initial_capital: 100000000, risk_per_trade: 0.01, max_position_fraction: 0.95, fee_bps: 0.5, slippage_bps: 5, atr_period: 14, stop_atr_multiple: 1.5, reward_risk_multiple: 2 }),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "مقایسه استراتژی‌ها ناموفق بود.");
      setComparison(body.results as StrategyComparison[]);
      setMessage(`مقایسه ${body.comparison_count} استراتژی برای ${ticker} با ${formatNumber(historyBody.candles.length)} کندل انجام شد.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "خطای ناشناخته در ارتباط با سرور.");
    } finally { setBusy(false); }
  };

  const runWalkForwardBacktest = async () => {
    const base = apiUrl.trim().replace(/\/+$/, "");
    const ticker = symbol.trim();
    const train = Number(trainBars);
    const test = Number(testBars);
    if (!base || !ticker) { setMessage("آدرس API و نماد را وارد کنید."); return; }
    if (!Number.isInteger(train) || !Number.isInteger(test) || train < 60 || test < 60) {
      setMessage("تعداد کندل‌های آموزش و آزمون باید عدد صحیح و حداقل ۶۰ باشد.");
      return;
    }
    setBusy(true);
    setWalkForward(null);
    setMessage("در حال دریافت تاریخچه و اجرای آزمون Walk-Forward...");
    try {
      const historyResponse = await fetch(`${base}/api/v1/market/candles/${encodeURIComponent(ticker)}?timeframe=1d&limit=500`);
      const historyBody = await historyResponse.json();
      if (!historyResponse.ok) throw new Error(typeof historyBody.detail === "string" ? historyBody.detail : "دریافت تاریخچه ناموفق بود.");
      if (!Array.isArray(historyBody.candles) || historyBody.candles.length < train + test) {
        throw new Error(`برای این تنظیمات حداقل ${train + test} کندل لازم است؛ تاریخچه دریافتی کافی نیست.`);
      }
      const response = await fetch(`${base}/api/v1/backtest/walk-forward`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          candles: historyBody.candles,
          train_bars: train,
          test_bars: test,
          step_bars: test,
          initial_capital: 100000000,
          risk_per_trade: 0.01,
          max_position_fraction: 0.95,
          fee_bps: 0.5,
          slippage_bps: 5,
          atr_period: 14,
          stop_atr_multiple: 1.5,
          reward_risk_multiple: 2,
          strategies: ["ema_rsi", "macd", "rsi_reversal"],
        }),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "آزمون Walk-Forward ناموفق بود.");
      setWalkForward(body as WalkForwardResult);
      setSelectedFold(null);
      setMessage(`آزمون خارج از نمونه برای ${ticker} انجام شد؛ ${formatNumber(body.evaluated_fold_count)} پنجره ارزیابی شد.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "خطای ناشناخته در ارتباط با سرور.");
    } finally { setBusy(false); }
  };


  const runCostSensitivity = async () => {
    const base = apiUrl.trim().replace(/\/+$/, "");
    const ticker = symbol.trim();
    if (!base || !ticker) { setMessage("آدرس API و نماد را وارد کنید."); return; }
    setBusy(true);
    setSensitivity(null);
    setMessage("در حال دریافت تاریخچه برای آزمون حساسیت هزینه‌ها...");
    try {
      const historyResponse = await fetch(`${base}/api/v1/market/candles/${encodeURIComponent(ticker)}?timeframe=1d&limit=500`);
      const historyBody = await historyResponse.json();
      if (!historyResponse.ok) throw new Error(typeof historyBody.detail === "string" ? historyBody.detail : "دریافت تاریخچه ناموفق بود.");
      if (!Array.isArray(historyBody.candles) || historyBody.candles.length < 60) throw new Error("برای آزمون حساسیت حداقل ۶۰ کندل روزانه معتبر لازم است.");
      const response = await fetch(`${base}/api/v1/backtest/sensitivity`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          candles: historyBody.candles,
          strategy: "ema_rsi",
          initial_capital: 100000000,
          risk_per_trade: 0.01,
          max_position_fraction: 0.95,
          atr_period: 14,
          stop_atr_multiple: 1.5,
          reward_risk_multiple: 2,
        }),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "آزمون حساسیت هزینه‌ها ناموفق بود.");
      setSensitivity(body as SensitivityResult);
      setMessage(`آزمون حساسیت برای ${ticker} با ${formatNumber(historyBody.candles.length)} کندل انجام شد.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "خطای ناشناخته در ارتباط با سرور.");
    } finally { setBusy(false); }
  };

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

  const equityPoints = walkForward?.equity_curve ?? [];
  const visibleEquityPoints = selectedFold === null
    ? equityPoints
    : equityPoints.filter((point) => point.fold === selectedFold);
  const chartSample = visibleEquityPoints.length > 36
    ? Array.from({ length: 36 }, (_, index) => visibleEquityPoints[Math.floor(index * (visibleEquityPoints.length - 1) / 35)])
    : visibleEquityPoints;
  const equityValues = chartSample.map((point) => point.equity);
  const minEquity = equityValues.length ? Math.min(...equityValues) : 0;
  const maxEquity = equityValues.length ? Math.max(...equityValues) : 0;
  const equityRange = maxEquity - minEquity;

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
          <TouchableOpacity accessibilityRole="button" disabled={busy} onPress={runStrategyComparison} style={[styles.secondaryButton, busy && styles.buttonDisabled]}>
            {busy ? <ActivityIndicator color="#65d6c4" /> : <Text style={styles.secondaryButtonText}>مقایسه سه استراتژی</Text>}
          </TouchableOpacity>
          <TouchableOpacity accessibilityRole="button" disabled={busy} onPress={runCostSensitivity} style={[styles.secondaryButton, busy && styles.buttonDisabled]}>
            {busy ? <ActivityIndicator color="#65d6c4" /> : <Text style={styles.secondaryButtonText}>آزمون حساسیت کارمزد و لغزش</Text>}
          </TouchableOpacity>
          <Text style={styles.fieldLabel}>تعداد کندل‌های آموزش</Text>
          <TextInput value={trainBars} onChangeText={setTrainBars} keyboardType="number-pad" style={styles.input} textAlign="right" />
          <Text style={styles.fieldLabel}>تعداد کندل‌های آزمون</Text>
          <TextInput value={testBars} onChangeText={setTestBars} keyboardType="number-pad" style={styles.input} textAlign="right" />
          <TouchableOpacity accessibilityRole="button" disabled={busy} onPress={runWalkForwardBacktest} style={[styles.secondaryButton, busy && styles.buttonDisabled]}>
            {busy ? <ActivityIndicator color="#65d6c4" /> : <Text style={styles.secondaryButtonText}>اجرای آزمون Walk-Forward</Text>}
          </TouchableOpacity>
          <Text style={styles.statusText}>{message}</Text>
        </View>


        {comparison.length > 0 && (
          <>
            <Text style={styles.section}>رتبه‌بندی استراتژی‌ها</Text>
            {comparison.map((item, index) => (
              <View key={item.strategy_id} style={styles.comparisonCard}>
                <View style={styles.comparisonHeader}>
                  <Text style={styles.rank}>#{formatNumber(index + 1)}</Text>
                  <Text style={styles.panelText}>{item.strategy}</Text>
                </View>
                <View style={styles.comparisonStats}>
                  <Text style={styles.comparisonValue}>بازده: {formatNumber(item.metrics.total_return_percent)}٪</Text>
                  <Text style={styles.comparisonValue}>افت سرمایه: {formatNumber(item.metrics.max_drawdown_percent)}٪</Text>
                  <Text style={styles.comparisonValue}>نرخ برد: {formatNumber(item.metrics.win_rate_percent)}٪</Text>
                  <Text style={styles.comparisonValue}>معاملات: {formatNumber(item.metrics.trade_count)}</Text>
                </View>
              </View>
            ))}
            <Text style={styles.hint}>رتبه‌بندی بر اساس بازده خالص و سپس افت سرمایه کمتر است؛ رتبه اول تضمین‌کننده آینده نیست.</Text>
          </>
        )}


        {sensitivity && (
          <>
            <Text style={styles.section}>مقاومت استراتژی در برابر هزینه‌ها</Text>
            {sensitivity.scenarios.map((scenario) => (
              <View key={scenario.id} style={styles.comparisonCard}>
                <Text style={styles.panelText}>{scenario.label}</Text>
                <View style={styles.comparisonStats}>
                  <Text style={styles.comparisonValue}>بازده خالص: {formatNumber(scenario.metrics.total_return_percent)}٪</Text>
                  <Text style={styles.comparisonValue}>افت سرمایه: {formatNumber(scenario.metrics.max_drawdown_percent)}٪</Text>
                  <Text style={styles.comparisonValue}>معاملات: {formatNumber(scenario.metrics.trade_count)}</Text>
                  <Text style={styles.comparisonValue}>نرخ برد: {formatNumber(scenario.metrics.win_rate_percent)}٪</Text>
                  <Text style={styles.comparisonValue}>کارمزد هر سمت: {formatNumber(scenario.fee_bps_per_side)} bps</Text>
                  <Text style={styles.comparisonValue}>لغزش هر سمت: {formatNumber(scenario.slippage_bps_per_side)} bps</Text>
                  <Text style={styles.comparisonValue}>تغییر سود خالص نسبت به پایه: {formatNumber(scenario.comparison_to_base.net_profit_delta)}</Text>
                  <Text style={styles.comparisonValue}>تغییر بازده نسبت به پایه: {formatNumber(scenario.comparison_to_base.return_delta_percentage_points)} واحد درصد</Text>
                  <Text style={styles.comparisonValue}>تغییر افت نسبت به پایه: {formatNumber(scenario.comparison_to_base.max_drawdown_delta_percentage_points)} واحد درصد</Text>
                </View>
              </View>
            ))}
            <View style={styles.panel}>
              <Text style={styles.warningText}>اثر نقدشوندگی: هنوز مدل نشده است؛ عمق سفارش و حجم قابل‌اجرای معتبر در دسترس نیست.</Text>
              <Text style={styles.hint}>{sensitivity.assumption_note}</Text>
              <Text style={styles.hint}>{sensitivity.warning}</Text>
            </View>
          </>
        )}

        {walkForward && (
          <>
            <Text style={styles.section}>نتایج آزمون خارج از نمونه</Text>
            <View style={styles.grid}>
              <Tile title="بازده مرکب آزمون" value={`${formatNumber(walkForward.metrics.total_return_percent)}٪`} note="فقط پنجره‌های خارج از نمونه" />
              <Tile title="افت سرمایه" value={`${formatNumber(walkForward.metrics.max_drawdown_percent)}٪`} note="بر اساس منحنی آزمون" />
              <Tile title="تعداد معاملات" value={formatNumber(walkForward.metrics.trade_count)} note="در دوره‌های آزمون" />
              <Tile title="نرخ برد" value={`${formatNumber(walkForward.metrics.win_rate_percent)}٪`} note="معاملات بسته‌شده آزمون" />
            </View>
            <Text style={styles.hint}>پنجره‌های ارزیابی‌شده: {formatNumber(walkForward.evaluated_fold_count)} · ردشده: {formatNumber(walkForward.skipped_fold_count)} · تأیید منبع داده: خیر</Text>
            <View style={styles.grid}>
              <Tile title="پنجره‌های مثبت" value={`${formatNumber(walkForward.metrics.positive_fold_count)} از ${formatNumber(walkForward.evaluated_fold_count)}`} note={`${formatNumber(walkForward.metrics.positive_fold_rate_percent)}٪ پنجره‌ها سودده`} />
              <Tile title="میانگین بازده پنجره" value={`${formatNumber(walkForward.metrics.average_fold_return_percent)}٪`} note="میانگین ساده بازده پنجره‌های آزمون" />
              <Tile title="بهترین پنجره" value={`${formatNumber(walkForward.metrics.best_fold_return_percent)}٪`} note="بیشترین بازده خارج از نمونه" />
              <Tile title="ضعیف‌ترین پنجره" value={`${formatNumber(walkForward.metrics.worst_fold_return_percent)}٪`} note="کمترین بازده خارج از نمونه" />
            </View>
            <View style={styles.panel}>
              <Text style={styles.panelText}>عملکرد آزمون بر اساس رژیم تشخیص‌داده‌شده در آموزش</Text>
              {(["bullish", "bearish", "sideways"] as const).map((regime) => {
                const item = walkForward.metrics.training_regime_performance[regime];
                const label = regime === "bullish" ? "صعودی" : regime === "bearish" ? "نزولی" : "خنثی";
                return (
                  <View key={regime} style={styles.comparisonCard}>
                    <Text style={styles.panelText}>{label} · {formatNumber(item?.fold_count ?? 0)} پنجره</Text>
                    <Text style={styles.comparisonValue}>میانگین بازده آزمون: {formatNumber(item?.average_test_return_percent ?? 0)}٪</Text>
                    <Text style={styles.comparisonValue}>بازده مرکب آزمون: {formatNumber(item?.compounded_test_return_percent ?? 0)}٪</Text>
                    <Text style={styles.comparisonValue}>پنجره مثبت: {formatNumber(item?.positive_fold_count ?? 0)} · نرخ مثبت: {formatNumber(item?.positive_fold_rate_percent ?? 0)}٪</Text>
                    <Text style={styles.comparisonValue}>میانگین افت سرمایه: {formatNumber(item?.average_test_drawdown_percent ?? 0)}٪</Text>
                  </View>
                );
              })}
              <Text style={styles.hint}>رژیم هر پنجره فقط از شیب خطی ۶۰ قیمت پایانی آخر دوره آموزش تعیین می‌شود؛ کندل‌های آزمون در این طبقه‌بندی دخالت ندارند. این برچسب، رژیم واقعی تمام دوره آزمون را تضمین نمی‌کند.</Text>
            </View>
            <Text style={styles.section}>عملکرد در رژیم‌های بازار</Text>
            <Text style={styles.hint}>رژیم هر پنجره فقط با EMA20 و EMA50 در داده‌های آموزش همان پنجره برچسب‌گذاری شده؛ این برچسب الزاماً وضعیت واقعی بازار در دوره آزمون نیست.</Text>
            <View style={styles.grid}>
              {(["bullish", "bearish", "sideways"] as const).map((regime) => {
                const item = walkForward.metrics.training_regime_performance[regime];
                const title = regime === "bullish" ? "آموزش صعودی" : regime === "bearish" ? "آموزش نزولی" : "آموزش خنثی";
                return <Tile key={regime} title={title} value={item ? String(formatNumber(item.average_test_return_percent)) + "٪" : "—"} note={item ? String(formatNumber(item.fold_count)) + " پنجره · مثبت: " + String(formatNumber(item.positive_fold_rate_percent)) + "٪ · افت میانگین: " + String(formatNumber(item.average_test_drawdown_percent)) + "٪" : "پنجره ارزیابی‌شده‌ای ندارد"} />;
              })}
            </View>
            <View style={styles.panel}>
              <Text style={styles.panelText}>تعداد دفعات انتخاب هر استراتژی</Text>
              {Object.entries(walkForward.metrics.strategy_selection_counts).map(([strategyId, count]) => (
                <Text key={strategyId} style={styles.comparisonValue}>{strategyId}: {formatNumber(count)} پنجره</Text>
              ))}
            </View>
            <View style={styles.panel}>
              <Text style={styles.panelText}>منحنی سرمایه خارج از نمونه</Text>
              <Text style={styles.hint}>هر ستون یک نقطه از مسیر سرمایه است؛ نمودار فقط داده‌های آزمون را نشان می‌دهد.</Text>
              <View style={styles.chartControls}>
                <TouchableOpacity onPress={() => setSelectedFold(null)} style={[styles.chartChip, selectedFold === null && styles.chartChipActive]}>
                  <Text style={[styles.chartChipText, selectedFold === null && styles.chartChipTextActive]}>همه پنجره‌ها</Text>
                </TouchableOpacity>
                {walkForward.folds.filter((fold) => fold.status === "evaluated").map((fold) => (
                  <TouchableOpacity key={fold.fold} onPress={() => setSelectedFold(fold.fold)} style={[styles.chartChip, selectedFold === fold.fold && styles.chartChipActive]}>
                    <Text style={[styles.chartChipText, selectedFold === fold.fold && styles.chartChipTextActive]}>پنجره {formatNumber(fold.fold)}</Text>
                  </TouchableOpacity>
                ))}
              </View>
              {chartSample.length > 0 ? (
                <View style={styles.chart}>
                  {chartSample.map((point, index) => {
                    const height = equityRange > 0 ? 14 + ((point.equity - minEquity) / equityRange) * 96 : 55;
                    return <View key={String(point.fold) + "-" + point.timestamp + "-" + index} style={[styles.chartBar, { height }]} />;
                  })}
                </View>
              ) : <Text style={styles.hint}>برای این پنجره داده‌ای جهت نمایش وجود ندارد.</Text>}
              <View style={styles.chartLabels}>
                <Text style={styles.hint}>کمینه: {formatNumber(minEquity)}</Text>
                <Text style={styles.hint}>بیشینه: {formatNumber(maxEquity)}</Text>
              </View>
            </View>
            {walkForward.folds.map((fold) => (
              <View key={fold.fold} style={styles.comparisonCard}>
                <Text style={styles.panelText}>پنجره {formatNumber(fold.fold)} · {fold.status === "evaluated" ? "ارزیابی شد" : "بدون معامله آموزشی"}</Text>
                <Text style={styles.comparisonValue}>رژیم تشخیص‌داده‌شده در آموزش: {fold.training_regime === "bullish" ? "صعودی" : fold.training_regime === "bearish" ? "نزولی" : fold.training_regime === "sideways" ? "خنثی" : "نامشخص"}</Text>
                <Text style={styles.comparisonValue}>استراتژی انتخاب‌شده: {fold.selected_strategy ?? "انتخاب نشد"}</Text>
                {fold.out_of_sample_metrics && (
                  <Text style={styles.comparisonValue}>بازده آزمون: {formatNumber(fold.out_of_sample_metrics.total_return_percent)}٪ · افت: {formatNumber(fold.out_of_sample_metrics.max_drawdown_percent)}٪ · معاملات: {formatNumber(fold.out_of_sample_metrics.trade_count)}</Text>
                )}
              </View>
            ))}
            <View style={styles.panel}><Text style={styles.warningText}>{walkForward.warning}</Text></View>
          </>
        )}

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
  secondaryButton: { borderColor: "#65d6c4", borderWidth: 1, borderRadius: 11, padding: 14, alignItems: "center", justifyContent: "center", minHeight: 48 },
  secondaryButtonText: { color: "#65d6c4", fontWeight: "800", fontSize: 15 },
  comparisonCard: { backgroundColor: "#151f30", borderRadius: 14, padding: 15, gap: 12 },
  comparisonHeader: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 10 },
  rank: { color: "#65d6c4", fontSize: 17, fontWeight: "800" },
  comparisonStats: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", gap: 8 },
  comparisonValue: { color: "#b8c8da", fontSize: 12 },
  chartControls: { flexDirection: "row", flexWrap: "wrap", gap: 7 },
  chartChip: { borderColor: "#304158", borderWidth: 1, borderRadius: 16, paddingHorizontal: 10, paddingVertical: 6 },
  chartChipActive: { backgroundColor: "#1c514d", borderColor: "#65d6c4" },
  chartChipText: { color: "#9eacc0", fontSize: 11 },
  chartChipTextActive: { color: "#d8fff7", fontWeight: "700" },
  chart: { height: 126, flexDirection: "row", alignItems: "flex-end", gap: 2, paddingTop: 8, borderBottomColor: "#304158", borderBottomWidth: 1 },
  chartBar: { flex: 1, minWidth: 2, backgroundColor: "#65d6c4", borderTopLeftRadius: 3, borderTopRightRadius: 3, opacity: 0.88 },
  chartLabels: { flexDirection: "row", justifyContent: "space-between" },
  statusText: { color: "#b8c8da", textAlign: "right", lineHeight: 22 },
  warningText: { color: "#f0c98c", textAlign: "right", lineHeight: 22 },
  footer: { color: "#77869a", textAlign: "center", fontSize: 11, marginTop: 20, marginBottom: 24 }
});
