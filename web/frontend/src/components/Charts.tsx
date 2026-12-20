import { useMemo } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { CalculateResponse } from "../types";
import {
  formatDateShort,
  formatDecimal,
  formatPercent,
  formatPrice,
  toNumber,
} from "../format";

interface ChartsProps {
  result: CalculateResponse;
}

const tooltipStyle = {
  background: "#0a1626",
  border: "1px solid rgba(148, 163, 184, 0.25)",
  borderRadius: 12,
  color: "#e8f0f7",
  fontSize: 12,
};

function ChartCard({
  title,
  subtitle,
  children,
  wide,
}: {
  title: string;
  subtitle: string;
  children: React.ReactNode;
  wide?: boolean;
}) {
  return (
    <section className={wide ? "chart-card chart-wide" : "chart-card"}>
      <div className="chart-heading">
        <div>
          <h3>{title}</h3>
          <p>{subtitle}</p>
        </div>
      </div>
      <div className="chart-body" role="img" aria-label={title}>
        {children}
      </div>
    </section>
  );
}

export function Charts({ result }: ChartsProps) {
  const priceYieldData = useMemo(
    () =>
      result.charts.price_yield.map((point) => ({
        yieldPct: toNumber(point.yield_rate) * 100,
        clean: toNumber(point.clean_price),
        dirty: toNumber(point.dirty_price),
      })),
    [result],
  );

  const cashFlowData = useMemo(
    () =>
      result.charts.cash_flows.map((flow) => ({
        label: formatDateShort(flow.payment_date),
        coupon: toNumber(flow.coupon),
        principal: toNumber(flow.principal),
        presentValue: toNumber(flow.present_value),
      })),
    [result],
  );

  const pieData = useMemo(
    () => [
      {
        name: "Coupon PV",
        value: toNumber(result.charts.pv_breakdown.coupons),
      },
      {
        name: "Principal PV",
        value: toNumber(result.charts.pv_breakdown.principal),
      },
    ],
    [result],
  );

  return (
    <div className="charts-grid">
      <ChartCard
        title="Price / yield curve"
        subtitle="Clean and dirty price across ±300 bp"
        wide
      >
        <ResponsiveContainer width="100%" height={300}>
          <LineChart
            data={priceYieldData}
            margin={{ top: 10, right: 18, left: 0, bottom: 4 }}
          >
            <CartesianGrid
              stroke="rgba(148, 163, 184, 0.12)"
              strokeDasharray="4 6"
            />
            <XAxis
              dataKey="yieldPct"
              type="number"
              domain={["dataMin", "dataMax"]}
              tickFormatter={(value) => `${Number(value).toFixed(1)}%`}
              stroke="#7086a0"
              tick={{ fontSize: 11 }}
              tickLine={false}
            />
            <YAxis
              domain={["auto", "auto"]}
              tickFormatter={(value) => Number(value).toFixed(1)}
              stroke="#7086a0"
              tick={{ fontSize: 11 }}
              tickLine={false}
              width={48}
            />
            <Tooltip
              contentStyle={tooltipStyle}
              labelFormatter={(value) =>
                `${Number(value).toFixed(3)}% yield`
              }
              formatter={(value, name) => [
                formatPrice(String(value)),
                name === "clean" ? "Clean price" : "Dirty price",
              ]}
            />
            <Legend
              wrapperStyle={{ fontSize: 12, color: "#a9bbcf" }}
              formatter={(value) =>
                value === "clean" ? "Clean" : "Dirty"
              }
            />
            <Line
              type="monotone"
              dataKey="clean"
              stroke="#2dd4bf"
              strokeWidth={2.5}
              dot={false}
              activeDot={{ r: 4 }}
              isAnimationActive={false}
            />
            <Line
              type="monotone"
              dataKey="dirty"
              stroke="#60a5fa"
              strokeWidth={2}
              strokeDasharray="6 5"
              dot={false}
              activeDot={{ r: 4 }}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </ChartCard>

      <ChartCard
        title="Cash-flow profile"
        subtitle="Future coupon and principal payments"
      >
        <ResponsiveContainer width="100%" height={260}>
          <BarChart
            data={cashFlowData}
            margin={{ top: 10, right: 10, left: 0, bottom: 4 }}
          >
            <CartesianGrid
              stroke="rgba(148, 163, 184, 0.12)"
              strokeDasharray="4 6"
              vertical={false}
            />
            <XAxis
              dataKey="label"
              stroke="#7086a0"
              tick={{ fontSize: 10 }}
              tickLine={false}
              interval="preserveStartEnd"
            />
            <YAxis
              stroke="#7086a0"
              tick={{ fontSize: 10 }}
              tickLine={false}
              width={44}
            />
            <Tooltip
              contentStyle={tooltipStyle}
              formatter={(value, name) => [
                formatPrice(String(value)),
                name === "coupon" ? "Coupon" : "Principal",
              ]}
            />
            <Bar
              dataKey="coupon"
              stackId="flows"
              fill="#2dd4bf"
              radius={[4, 4, 0, 0]}
              isAnimationActive={false}
            />
            <Bar
              dataKey="principal"
              stackId="flows"
              fill="#60a5fa"
              radius={[4, 4, 0, 0]}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </ChartCard>

      <ChartCard
        title="Present-value split"
        subtitle="Dirty price contribution by cash-flow type"
      >
        <ResponsiveContainer width="100%" height={260}>
          <PieChart>
            <Pie
              data={pieData}
              dataKey="value"
              nameKey="name"
              cx="50%"
              cy="50%"
              innerRadius={55}
              outerRadius={88}
              paddingAngle={4}
              stroke="#07111f"
              strokeWidth={3}
              isAnimationActive={false}
            >
              <Cell fill="#2dd4bf" />
              <Cell fill="#60a5fa" />
            </Pie>
            <Tooltip
              contentStyle={tooltipStyle}
              formatter={(value) => formatPrice(String(value))}
            />
            <Legend
              wrapperStyle={{ fontSize: 12, color: "#a9bbcf" }}
            />
          </PieChart>
        </ResponsiveContainer>
      </ChartCard>

      <ChartCard
        title="Curve checkpoints"
        subtitle="Selected points from the generated curve"
        wide
      >
        <div className="checkpoint-grid">
          {priceYieldData
            .filter((_, index) => index % 4 === 0)
            .map((point) => (
              <div className="checkpoint" key={point.yieldPct}>
                <span>{formatPercent(String(point.yieldPct / 100), 2)}</span>
                <strong>{formatDecimal(String(point.clean), 3)}</strong>
              </div>
            ))}
        </div>
      </ChartCard>
    </div>
  );
}
