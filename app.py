"""
价格监控 Web 面板
启动命令：streamlit run app.py
默认访问：http://localhost:8501
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from analysis.tracker import get_summary
from config.loader import get_settings
from crawler import search_products
from scheduler.tasks import run_crawl_job
from storage.database import get_session, init_db
from storage.repository import PriceRepository, ProductRepository
from utils.helpers import detect_platform

# 平台显示名映射
_PLATFORM_LABELS = {"jd": "京东", "taobao": "淘宝 / 天猫", "amazon": "亚马逊"}

# ── 页面基础配置 ────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="商品价格监控",
    page_icon="🛍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# 全局样式微调：表格行高、指标卡字号
st.markdown("""
<style>
[data-testid="stMetric"] { background: #f8f9fa; border-radius: 8px; padding: 12px; }
[data-testid="stMetricValue"] { font-size: 1.4rem !important; }
</style>
""", unsafe_allow_html=True)


# ── 数据库初始化 ────────────────────────────────────────────────────────────
# 每次 Streamlit rerun 都调用，init_db 内部幂等（已有 SessionFactory 则直接复用）
_cfg = get_settings()
init_db(_cfg.database.path)


# ── 数据读取函数 ────────────────────────────────────────────────────────────

def _load_products():
    with get_session() as s:
        return ProductRepository(s).list_all()


def _load_history(product_id: int, limit: int = 500):
    with get_session() as s:
        records = PriceRepository(s).get_history(product_id, limit=limit)
    return list(reversed(records))   # 转为时间正序


# ── 侧边栏 ─────────────────────────────────────────────────────────────────

with st.sidebar:
    st.title("🛍 价格监控")
    st.caption("实时追踪电商商品价格变动")
    st.divider()

    # ── 关键词搜索（主入口）──────────────────────────────────────────────
    st.subheader("搜索商品")

    keyword_input = st.text_input(
        "输入商品关键词",
        placeholder="例如：笔记本电脑、耳机、手机",
        key="kw_input",
    )
    platform_key = st.selectbox(
        "选择平台",
        list(_PLATFORM_LABELS.keys()),
        format_func=lambda x: _PLATFORM_LABELS[x],
        key="platform_sel",
    )
    result_limit = st.slider("最多显示结果数", min_value=5, max_value=20, value=10, key="limit_sl")

    search_btn = st.button(
        "🔍 搜索",
        use_container_width=True,
        type="primary",
        disabled=not keyword_input.strip(),
    )

    if search_btn and keyword_input.strip():
        kw = keyword_input.strip()
        with st.spinner(f"正在搜索「{kw}」…"):
            hits = search_products(platform_key, kw, limit=result_limit)
        # 存入 session_state，供下方选择 UI 使用
        st.session_state["sr_hits"]     = hits
        st.session_state["sr_keyword"]  = kw
        st.session_state["sr_platform"] = platform_key

    # ── 搜索结果选择区 ────────────────────────────────────────────────────
    if st.session_state.get("sr_hits") is not None:
        hits   = st.session_state["sr_hits"]
        kw     = st.session_state.get("sr_keyword", "")
        p_name = _PLATFORM_LABELS.get(st.session_state.get("sr_platform", ""), "")

        if not hits:
            st.warning(f"「{kw}」在 {p_name} 未找到结果，换个关键词试试。")
        else:
            st.caption(f"**{p_name}** 搜到 {len(hits)} 条，勾选要监控的商品：")
            names = [r.name[:44] for r in hits]

            # multiselect 让用户多选，默认不选任何
            chosen_names = st.multiselect(
                "选择商品",
                options=names,
                default=[],
                key="sr_multisel",
                label_visibility="collapsed",
            )

            if chosen_names:
                target_price = st.number_input(
                    "设目标价（元，可选）",
                    min_value=0.0, value=0.0, step=10.0,
                    help="低于此价时触发通知；0 = 不通知，只记录",
                    key="sr_target",
                )
                if st.button("➕ 添加选中商品", use_container_width=True, type="primary", key="sr_add"):
                    added = 0
                    for chosen_name in chosen_names:
                        idx = names.index(chosen_name)
                        r   = hits[idx]
                        with get_session() as s:
                            repo = ProductRepository(s)
                            if not repo.get_by_url(r.url):
                                p = repo.add(
                                    url=r.url,
                                    platform=r.platform,
                                    target_price=target_price if target_price > 0 else None,
                                )
                                repo.update_name(p.id, r.name)
                                added += 1
                    # 添加完成后清空搜索结果，刷新主区域
                    del st.session_state["sr_hits"]
                    st.success(f"已添加 {added} 个商品！点击「立即抓取」获取最新价格。")
                    st.rerun()

    st.divider()

    # ── 直接输入 URL（高级选项，折叠）────────────────────────────────────
    with st.expander("🔗 直接输入 URL（高级）"):
        with st.form("url_form", clear_on_submit=True):
            url_input = st.text_input("商品 URL", placeholder="粘贴完整商品链接")
            url_target = st.number_input("目标价格（可选）", min_value=0.0, value=0.0, step=10.0)
            url_btn = st.form_submit_button("添加", use_container_width=True)
        if url_btn:
            url = url_input.strip()
            if not url:
                st.error("请输入商品 URL")
            else:
                platform = detect_platform(url)
                target = url_target if url_target > 0 else None
                with get_session() as s:
                    repo = ProductRepository(s)
                    if repo.get_by_url(url):
                        st.warning("该商品已在监控列表中")
                    else:
                        p = repo.add(url=url, platform=platform, target_price=target)
                        st.success(f"已添加 ID={p.id}  平台={platform}")
                st.rerun()

    st.divider()

    # ── 手动抓取 ──────────────────────────────────────────────────────────
    st.subheader("手动抓取")
    if st.button("🔄 立即抓取所有商品", use_container_width=True):
        with st.spinner("正在抓取，请稍候…"):
            ok, fail = run_crawl_job()
        if ok:
            st.success(f"完成：成功 {ok} 个，失败/跳过 {fail} 个")
        else:
            st.error(f"全部失败（{fail} 个），请检查网络或查看日志")
        st.rerun()

    st.divider()
    st.caption("💡 定时自动抓取：\n`python main.py schedule`")


# ── 主界面 ─────────────────────────────────────────────────────────────────

st.title("商品价格监控面板")

products = _load_products()

# 空状态引导
if not products:
    st.info("还没有监控商品。在左侧栏粘贴商品 URL 即可开始监控。")
    st.stop()

# ── 顶部指标卡 ──────────────────────────────────────────────────────────────

active_count = sum(1 for p in products if p.is_active)

below_target = 0
for p in products:
    if p.target_price:
        with get_session() as s:
            latest = PriceRepository(s).get_latest(p.id)
        if latest and latest.price <= p.target_price:
            below_target += 1

c1, c2, c3, c4 = st.columns(4)
c1.metric("监控商品总数", len(products))
c2.metric("监控中", active_count)
c3.metric("已停止", len(products) - active_count)
c4.metric("已达目标价 🎯", below_target, help="当前价格已低于目标价的商品数量")

st.divider()

# ── 商品总览表格 ────────────────────────────────────────────────────────────

st.subheader("商品列表")

rows = []
for p in products:
    with get_session() as s:
        pr = PriceRepository(s)
        latest  = pr.get_latest(p.id)
        lowest  = pr.get_lowest_price(p.id)
        records = pr.get_history(p.id, limit=1)   # 只取数量信息

    current = f"¥{latest.price:,.2f}" if latest else "未抓取"
    target  = f"¥{p.target_price:,.2f}" if p.target_price else "—"
    low     = f"¥{lowest:,.2f}" if lowest else "—"

    # 当前价低于目标价时加高亮标记
    flag = " 🎯" if (p.target_price and latest and latest.price <= p.target_price) else ""

    rows.append({
        "ID":   p.id,
        "平台": (p.platform or "?").upper(),
        "商品名称": (p.name or p.url)[:55],
        "当前价格": current + flag,
        "目标价格": target,
        "历史最低": low,
        "记录条数": len(pr.get_history(p.id, limit=10000)),  # 实际记录数
        "状态":  "✅ 监控中" if p.is_active else "⏸ 已停止",
    })

df = pd.DataFrame(rows)
st.dataframe(df, use_container_width=True, hide_index=True)

st.divider()

# ── 价格走势详情 ────────────────────────────────────────────────────────────

st.subheader("价格走势详情")

# 下拉选择商品
options = {f"[{p.id}] {(p.name or p.url)[:50]}": p.id for p in products}
chosen_label = st.selectbox("选择要查看的商品", list(options.keys()))
chosen_id    = options[chosen_label]
product      = next(p for p in products if p.id == chosen_id)

records = _load_history(chosen_id)

if not records:
    st.warning("该商品暂无价格记录，请点击左侧「立即抓取所有商品」获取价格数据。")
else:
    # 统计摘要卡片
    summary = get_summary(chosen_id)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("当前价格", f"¥{summary.current_price:,.2f}" if summary.current_price else "—")
    m2.metric(
        "历史最低",
        f"¥{summary.lowest_price:,.2f}" if summary.lowest_price else "—",
        delta=f"{((summary.current_price - summary.lowest_price) / summary.lowest_price * 100):+.1f}% 高于最低"
        if (summary.current_price and summary.lowest_price and summary.current_price != summary.lowest_price)
        else None,
        delta_color="inverse",
    )
    m3.metric("历史均价", f"¥{summary.average_price:,.2f}" if summary.average_price else "—")
    m4.metric(
        "相对最高降幅",
        f"{summary.drop_from_highest:.1f}%" if summary.drop_from_highest is not None else "—",
        help="(历史最高 - 当前价) ÷ 历史最高",
    )

    # Plotly 交互走势图
    dates  = [r.recorded_at for r in records]
    prices = [r.price for r in records]

    fig = go.Figure()

    # 价格折线 + 半透明填充
    fig.add_trace(go.Scatter(
        x=dates,
        y=prices,
        mode="lines+markers",
        name="价格",
        line=dict(color="#2196F3", width=2.5),
        marker=dict(size=5, color="#2196F3"),
        fill="tozeroy",
        fillcolor="rgba(33,150,243,0.07)",
        hovertemplate="%{x|%Y-%m-%d %H:%M}<br><b>¥%{y:,.2f}</b><extra></extra>",
    ))

    # 目标价参考线
    if product.target_price:
        fig.add_hline(
            y=product.target_price,
            line_dash="dash",
            line_color="#F44336",
            line_width=1.8,
            annotation_text=f"目标价 ¥{product.target_price:,.2f}",
            annotation_position="bottom right",
            annotation_font_color="#F44336",
            annotation_bgcolor="rgba(255,255,255,0.8)",
        )

    # 最低价标注
    min_price = min(prices)
    min_date  = dates[prices.index(min_price)]
    fig.add_annotation(
        x=min_date, y=min_price,
        text=f"最低 ¥{min_price:,.2f}",
        showarrow=True, arrowhead=2, arrowwidth=1.5,
        arrowcolor="#4CAF50", font=dict(color="#4CAF50", size=12),
        bgcolor="white", bordercolor="#4CAF50", borderwidth=1,
        ay=-40,
    )

    # 最高价标注
    max_price = max(prices)
    max_date  = dates[prices.index(max_price)]
    fig.add_annotation(
        x=max_date, y=max_price,
        text=f"最高 ¥{max_price:,.2f}",
        showarrow=True, arrowhead=2, arrowwidth=1.5,
        arrowcolor="#FF9800", font=dict(color="#FF9800", size=12),
        bgcolor="white", bordercolor="#FF9800", borderwidth=1,
        ay=40,
    )

    fig.update_layout(
        height=430,
        xaxis_title="日期",
        yaxis_title="价格 (¥)",
        yaxis_tickprefix="¥",
        yaxis_tickformat=",.0f",
        hovermode="x unified",
        showlegend=False,
        margin=dict(l=10, r=10, t=20, b=10),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(gridcolor="rgba(0,0,0,0.05)", showgrid=True),
        yaxis=dict(gridcolor="rgba(0,0,0,0.05)", showgrid=True),
    )

    st.plotly_chart(fig, use_container_width=True)

    # 可折叠的历史明细表
    with st.expander(f"📋 查看全部 {len(records)} 条历史价格记录"):
        detail_rows = [
            {
                "时间":   r.recorded_at.strftime("%Y-%m-%d %H:%M"),
                "价格":   f"¥{r.price:,.2f}",
                "货币":   r.currency,
                "有货":   "✅" if r.is_available else "❌",
            }
            for r in reversed(records)   # 最新的在表格最上方
        ]
        st.dataframe(pd.DataFrame(detail_rows), use_container_width=True, hide_index=True)
