import React from "react";
import { SafeAreaView, ScrollView, StyleSheet, Text, View } from "react-native";
import { StatusBar } from "expo-status-bar";

const Tile = ({ title, value, note }: { title: string; value: string; note: string }) => (
  <View style={styles.tile}>
    <Text style={styles.tileTitle}>{title}</Text>
    <Text style={styles.tileValue}>{value}</Text>
    <Text style={styles.note}>{note}</Text>
  </View>
);

export default function App() {
  return (
    <SafeAreaView style={styles.safe}>
      <StatusBar style="light" />
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.eyebrow}>BOURSEYAR SMART · نسخه ۰٫۱</Text>
        <Text style={styles.heading}>بورس‌یار هوشمند</Text>
        <Text style={styles.subtitle}>مرکز پایش و تحلیل بازار سرمایه ایران</Text>
        <View style={styles.notice}>
          <Text style={styles.noticeTitle}>حالت آزمایشی</Text>
          <Text style={styles.noticeText}>اتصال داده زنده هنوز فعال نشده است؛ قیمت یا سیگنال واقعی نمایش داده نمی‌شود.</Text>
        </View>
        <Text style={styles.section}>نمای کلی بازار</Text>
        <View style={styles.grid}>
          <Tile title="وضعیت بازار" value="آزمایشی" note="منتظر منبع داده معتبر" />
          <Tile title="نمادهای دیده‌بان" value="۰" note="هنوز نمادی اضافه نشده" />
          <Tile title="سیگنال‌ها" value="—" note="پس از اتصال داده فعال می‌شود" />
          <Tile title="سبد سهام" value="—" note="در نسخه بعدی" />
        </View>
        <Text style={styles.section}>ابزارهای تحلیلی</Text>
        <View style={styles.panel}>
          <Text style={styles.panelText}>تحلیل تکنیکال · RSI · MACD · میانگین متحرک · باند بولینگر</Text>
          <Text style={styles.panelText}>روندها · حمایت و مقاومت · هشدار · بک‌تست</Text>
        </View>
        <Text style={styles.footer}>تحلیل‌ها احتمالی هستند و سود را تضمین نمی‌کنند.</Text>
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
  footer: { color: "#77869a", textAlign: "center", fontSize: 11, marginTop: 20, marginBottom: 24 }
});
