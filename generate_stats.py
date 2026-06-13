import pandas as pd
import json
import re
from pathlib import Path
from collections import Counter

def parse_date(row):
    dates = []
    for col in row.index:
        if "日期" in col and pd.notna(row[col]) and str(row[col]).strip():
            dates.append(str(row[col]).strip())
    if dates:
        return dates[-1]
    return None

def extract_rating(rating_str):
    if pd.isna(rating_str): return None
    m = re.search(r'(\d)', str(rating_str))
    if m: return int(m.group(1))
    return None

def generate_tab_data(df, category_name=None):
    if df.empty:
        return {}
    data = {}
    
    # 1. Overview
    if category_name:
        status_counts = df.groupby('status').size().to_dict()
        
        if category_name == "音乐":
            statuses = ["想听", "在听", "听过"]
        elif category_name == "电影":
            statuses = ["想看", "在看", "看过"]
        elif category_name == "图书":
            statuses = ["想读", "在读", "读过"]
        else:
            statuses = ["想看/读/听", "在看/读/听", "看过/读/听"]
            
        data['overview'] = {
            'statuses': statuses,
            'counts': [
                status_counts.get("想看/读/听", 0),
                status_counts.get("在看/读/听", 0),
                status_counts.get("看过/读/听", 0)
            ]
        }
    else:
        overview = df.groupby(['category', 'status']).size().unstack(fill_value=0)
        data['overview'] = overview.to_dict(orient='index')

    # 2. Yearly
    if category_name:
        yearly = df.groupby('year').size().sort_index()
        data['yearly'] = {
            'years': yearly.index.tolist(),
            'counts': yearly.values.tolist()
        }
    else:
        yearly = df.groupby(['year', 'category']).size().unstack(fill_value=0).sort_index()
        data['yearly'] = {
            'years': yearly.index.tolist(),
            'series': {col: yearly[col].tolist() for col in yearly.columns}
        }

    # 3. Ratings
    if category_name:
        rating_dist = df[df['rating'].notnull()].groupby('rating').size().to_dict()
        data['ratings'] = {
            'stars': [f"{i}星" for i in range(1, 6)],
            'counts': [rating_dist.get(i, 0) for i in range(1, 6)]
        }
    else:
        rating_dist = df[df['rating'].notnull()].groupby(['rating', 'category']).size().unstack(fill_value=0)
        data['ratings'] = {
            'stars': [f"{i}星" for i in range(1, 6)],
            'series': {col: [int(rating_dist.get(col, {}).get(i, 0)) for i in range(1, 6)] for col in rating_dist.columns}
        }
            
    # 4. Tags
    tag_counter = Counter()
    for tags in df['tags']:
        tag_counter.update(tags)
    top_tags = tag_counter.most_common(20)
    data['tags'] = {
        'names': [t[0] for t in top_tags],
        'values': [t[1] for t in top_tags]
    }
    
    # 5. Genre and Performer (only for music/movie)
    if category_name in ("音乐", "电影"):
        # Genre
        genre_counter = Counter()
        for g in df.get('genre', []):
            if pd.notna(g):
                genre_counter.update([x.strip() for x in str(g).split('/') if x.strip()])
        top_genres = genre_counter.most_common(15)
        data['genres'] = {
            'names': [t[0] for t in top_genres],
            'values': [t[1] for t in top_genres]
        }
        
    if category_name == "音乐":
        # Performer
        performer_counter = Counter()
        for p in df.get('performer', []):
            if pd.notna(p):
                performer_counter.update([x.strip() for x in str(p).split('/') if x.strip()])
        top_performers = performer_counter.most_common(15)
        data['performers'] = {
            'names': [t[0] for t in top_performers],
            'values': [t[1] for t in top_performers]
        }

    if category_name == "图书":
        # Author
        author_counter = Counter()
        for a in df.get('author', []):
            if pd.notna(a):
                author_counter.update([x.strip() for x in str(a).split('/') if x.strip()])
        top_authors = author_counter.most_common(15)
        data['authors'] = {
            'names': [t[0] for t in top_authors],
            'values': [t[1] for t in top_authors]
        }
        
    if category_name == "电影":
        # Director
        director_counter = Counter()
        for d in df.get('director', []):
            if pd.notna(d):
                director_counter.update([x.strip() for x in str(d).split('/') if x.strip()])
        top_directors = director_counter.most_common(15)
        data['directors'] = {
            'names': [t[0] for t in top_directors],
            'values': [t[1] for t in top_directors]
        }
        
        # Country
        country_counter = Counter()
        for c in df.get('country', []):
            if pd.notna(c):
                country_counter.update([x.strip() for x in str(c).split('/') if x.strip()])
        top_countries = country_counter.most_common(15)
        data['countries'] = {
            'names': [t[0] for t in top_countries],
            'values': [t[1] for t in top_countries]
        }

    if category_name in ("音乐", "图书", "电影"):
        # Release Year
        release_yearly = df[df['release_year'].notna()].groupby('release_year').size().sort_index()
        data['release_yearly'] = {
            'years': release_yearly.index.tolist(),
            'counts': release_yearly.values.tolist()
        }

    # 6. Timeline
    if category_name:
        monthly = df.groupby('month').size().sort_index()
        data['timeline'] = {
            'months': monthly.index.tolist(),
            'counts': monthly.values.tolist()
        }
    else:
        monthly = df.groupby(['month', 'category']).size().unstack(fill_value=0).sort_index()
        data['timeline'] = {
            'months': monthly.index.tolist(),
            'series': {col: monthly[col].tolist() for col in monthly.columns}
        }
        
    return data

def process_data():
    base_dir = Path("exports/latest")
    files = {
        "电影": base_dir / "filmdb.xlsx",
        "图书": base_dir / "bookdb.xlsx",
        "音乐": base_dir / "musicdb.xlsx"
    }
    
    all_data = []
    
    for category, path in files.items():
        if not path.exists():
            continue
        try:
            df = pd.read_excel(path)
            for _, row in df.iterrows():
                date_str = parse_date(row)
                status = "未知"
                if "想看日期" in row and pd.notna(row.get("想看日期")): status = "想看/读/听"
                elif "想读日期" in row and pd.notna(row.get("想读日期")): status = "想看/读/听"
                elif "想听日期" in row and pd.notna(row.get("想听日期")): status = "想看/读/听"
                
                if "在看日期" in row and pd.notna(row.get("在看日期")): status = "在看/读/听"
                elif "在读日期" in row and pd.notna(row.get("在读日期")): status = "在看/读/听"
                elif "在听日期" in row and pd.notna(row.get("在听日期")): status = "在看/读/听"
                
                if "看过日期" in row and pd.notna(row.get("看过日期")): status = "看过/读/听"
                elif "读过日期" in row and pd.notna(row.get("读过日期")): status = "看过/读/听"
                elif "听过日期" in row and pd.notna(row.get("听过日期")): status = "看过/读/听"
                
                rating = extract_rating(row.get("个人评分"))
                
                tags = []
                tags_str = row.get("标签")
                if pd.notna(tags_str):
                    tags = [t.strip() for t in str(tags_str).replace('标签:', '').split() if t.strip()]
                
                year = None
                month = None
                if date_str and len(date_str) >= 7:
                    year = date_str[:4]
                    month = date_str[:7]
                    
                genre = row.get("流派") if pd.notna(row.get("流派")) else (row.get("类型") if "类型" in row and pd.notna(row.get("类型")) else None)
                performer = row.get("表演者") if "表演者" in row else None
                author = row.get("作者") if "作者" in row else None
                director = row.get("导演") if "导演" in row else None
                country = row.get("制片国家/地区") if "制片国家/地区" in row else None
                
                release_date = row.get("发行时间") if pd.notna(row.get("发行时间")) else (row.get("出版年") if pd.notna(row.get("出版年")) else (row.get("上映日期") if pd.notna(row.get("上映日期")) else row.get("首播")))
                release_year = None
                if pd.notna(release_date):
                    m = re.search(r'(\d{4})', str(release_date))
                    if m:
                        release_year = m.group(1)
                
                all_data.append({
                    "category": category,
                    "status": status,
                    "date": date_str,
                    "year": year,
                    "month": month,
                    "rating": rating,
                    "tags": tags,
                    "genre": genre,
                    "performer": performer,
                    "author": author,
                    "director": director,
                    "country": country,
                    "release_year": release_year
                })
        except Exception as e:
            print(f"Error processing {path}: {e}")
            
    df_all = pd.DataFrame(all_data)
    if df_all.empty:
        print("No data found!")
        return {}

    stats_json = {}
    stats_json['comprehensive'] = generate_tab_data(df_all)
    
    for cat in ["图书", "电影", "音乐"]:
        df_cat = df_all[df_all['category'] == cat]
        stats_json[cat] = generate_tab_data(df_cat, category_name=cat)

    return stats_json

def generate_html(stats_json):
    html_template = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>豆瓣个人数据全景看板 2.0</title>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.5.0/dist/echarts.min.js"></script>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600&display=swap" rel="stylesheet">
    <style>
        :root {{
            --bg-color: #0f172a;
            --card-bg: rgba(30, 41, 59, 0.7);
            --text-main: #f8fafc;
            --text-muted: #94a3b8;
            --accent: #38bdf8;
        }}
        body {{
            margin: 0;
            padding: 20px;
            background-color: var(--bg-color);
            color: var(--text-main);
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            min-height: 100vh;
            background-image: 
                radial-gradient(at 0% 0%, rgba(15, 23, 42, 1) 0, transparent 50%), 
                radial-gradient(at 50% 0%, rgba(56, 189, 248, 0.1) 0, transparent 50%), 
                radial-gradient(at 100% 0%, rgba(139, 92, 246, 0.1) 0, transparent 50%);
        }}
        header {{
            text-align: center;
            margin-bottom: 30px;
            animation: fadeIn 1s ease-out;
        }}
        h1 {{
            font-size: 2.5rem;
            font-weight: 600;
            margin: 0;
            background: linear-gradient(to right, #38bdf8, #8b5cf6);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }}
        nav {{
            display: flex;
            justify-content: center;
            gap: 15px;
            margin-bottom: 30px;
        }}
        button.tab-btn {{
            background: rgba(255, 255, 255, 0.05);
            border: 1px solid rgba(255, 255, 255, 0.1);
            color: var(--text-muted);
            padding: 10px 25px;
            border-radius: 30px;
            font-size: 1rem;
            font-family: inherit;
            cursor: pointer;
            transition: all 0.3s ease;
            backdrop-filter: blur(10px);
        }}
        button.tab-btn:hover {{
            background: rgba(255, 255, 255, 0.1);
            color: var(--text-main);
        }}
        button.tab-btn.active {{
            background: linear-gradient(to right, #38bdf8, #8b5cf6);
            color: white;
            border-color: transparent;
            box-shadow: 0 4px 15px rgba(56, 189, 248, 0.4);
        }}
        .grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(450px, 1fr));
            gap: 25px;
            max-width: 1400px;
            margin: 0 auto;
            animation: fadeIn 0.5s ease-out;
        }}
        .card {{
            background: var(--card-bg);
            border-radius: 20px;
            padding: 20px;
            box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
            backdrop-filter: blur(12px);
            border: 1px solid rgba(255, 255, 255, 0.05);
            transition: transform 0.3s ease, box-shadow 0.3s ease;
        }}
        .card:hover {{
            transform: translateY(-5px);
            box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.2);
            border: 1px solid rgba(255, 255, 255, 0.1);
        }}
        .chart-container {{
            width: 100%;
            height: 350px;
        }}
        #timelineCard {{ grid-column: 1 / -1; }}
        
        @keyframes fadeIn {{
            from {{ opacity: 0; }}
            to {{ opacity: 1; }}
        }}
        @media (max-width: 768px) {{
            .grid {{ grid-template-columns: 1fr; }}
            #timelineCard {{ grid-column: auto; }}
        }}
        #empty-state {{
            display: none;
            text-align: center;
            padding: 50px;
            font-size: 1.2rem;
            color: var(--text-muted);
        }}
    </style>
</head>
<body>

    <header>
        <h1>豆瓣个人数据全景看板</h1>
    </header>

    <nav id="tabs">
        <button class="tab-btn active" onclick="switchTab('comprehensive')">✨ 综合</button>
        <button class="tab-btn" onclick="switchTab('图书')">📚 书籍</button>
        <button class="tab-btn" onclick="switchTab('电影')">🎬 影视</button>
        <button class="tab-btn" onclick="switchTab('音乐')">🎵 音乐</button>
    </nav>

    <div id="empty-state">该分类下暂无数据或数据不够</div>

    <div class="grid" id="dashboard-grid">
        <div class="card"><div id="overviewChart" class="chart-container"></div></div>
        <div class="card"><div id="yearlyChart" class="chart-container"></div></div>
        <div class="card"><div id="ratingChart" class="chart-container"></div></div>
        <div class="card"><div id="tagChart" class="chart-container"></div></div>
        <div class="card" id="genreCard" style="display: none;"><div id="genreChart" class="chart-container"></div></div>
        <div class="card" id="performerCard" style="display: none;"><div id="performerChart" class="chart-container"></div></div>
        <div class="card" id="authorCard" style="display: none;"><div id="authorChart" class="chart-container"></div></div>
        <div class="card" id="directorCard" style="display: none;"><div id="directorChart" class="chart-container"></div></div>
        <div class="card" id="countryCard" style="display: none;"><div id="countryChart" class="chart-container"></div></div>
        <div class="card" id="releaseYearCard" style="display: none;"><div id="releaseYearChart" class="chart-container"></div></div>
        <div class="card" id="timelineCard"><div id="timelineChart" class="chart-container" style="height: 400px;"></div></div>
    </div>

    <script>
        const statsData = {json.dumps(stats_json)};
        const theme = 'dark';
        const colors = {{ '电影': '#f43f5e', '图书': '#10b981', '音乐': '#8b5cf6', '综合': '#38bdf8' }};

        const commonOptions = {{
            backgroundColor: 'transparent',
            textStyle: {{ fontFamily: 'Inter' }},
            tooltip: {{ trigger: 'axis', backgroundColor: 'rgba(30, 41, 59, 0.9)', borderColor: '#334155', textStyle: {{ color: '#f8fafc' }} }}
        }};

        // Init charts
        const overviewChart = echarts.init(document.getElementById('overviewChart'), theme);
        const yearlyChart = echarts.init(document.getElementById('yearlyChart'), theme);
        const ratingChart = echarts.init(document.getElementById('ratingChart'), theme);
        const tagChart = echarts.init(document.getElementById('tagChart'), theme);
        const genreChart = echarts.init(document.getElementById('genreChart'), theme);
        const performerChart = echarts.init(document.getElementById('performerChart'), theme);
        const authorChart = echarts.init(document.getElementById('authorChart'), theme);
        const directorChart = echarts.init(document.getElementById('directorChart'), theme);
        const countryChart = echarts.init(document.getElementById('countryChart'), theme);
        const releaseYearChart = echarts.init(document.getElementById('releaseYearChart'), theme);
        const timelineChart = echarts.init(document.getElementById('timelineChart'), theme);

        function switchTab(tabId) {{
            // Update active class
            document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
            event.currentTarget.classList.add('active');

            const data = statsData[tabId];
            if (!data || Object.keys(data).length === 0) {{
                document.getElementById('dashboard-grid').style.display = 'none';
                document.getElementById('empty-state').style.display = 'block';
                return;
            }}
            document.getElementById('dashboard-grid').style.display = 'grid';
            document.getElementById('empty-state').style.display = 'none';

            const isComp = tabId === 'comprehensive';
            const mainColor = isComp ? '#38bdf8' : colors[tabId];

            // 1. Overview
            const overviewOpt = {{
                ...commonOptions,
                tooltip: {{ trigger: isComp ? 'axis' : 'item' }},
                title: {{ text: isComp ? '全平台标记漏斗' : `${{tabId}}状态漏斗`, textStyle: {{ color: '#f8fafc', fontSize: 16 }} }},
                legend: isComp ? {{ data: ["想看/读/听", "在看/读/听", "看过/读/听"], bottom: 0, textStyle: {{ color: '#94a3b8' }} }} : undefined,
                grid: {{ left: '5%', right: '5%', bottom: isComp ? '15%' : '10%', top: '15%', containLabel: true }},
                xAxis: isComp ? {{ type: 'value', splitLine: {{ lineStyle: {{ color: '#334155' }} }} }} : {{ type: 'category', data: data.overview.statuses }},
                yAxis: isComp ? {{ type: 'category', data: Object.keys(data.overview) }} : {{ type: 'value', splitLine: {{ lineStyle: {{ color: '#334155' }} }} }},
                series: isComp ? 
                    ["想看/读/听", "在看/读/听", "看过/读/听"].map(status => ({{
                        name: status, type: 'bar', stack: 'total',
                        data: Object.keys(data.overview).map(cat => data.overview[cat][status] || 0)
                    }})) :
                    [{{ type: 'bar', data: data.overview.counts, itemStyle: {{ color: mainColor, borderRadius: [4,4,0,0] }} }}]
            }};
            overviewChart.setOption(overviewOpt, true);

            // 2. Yearly
            const yearlyOpt = {{
                ...commonOptions,
                title: {{ text: isComp ? '跨平台年度大比拼' : `${{tabId}}历年标记趋势`, textStyle: {{ color: '#f8fafc', fontSize: 16 }} }},
                legend: isComp ? {{ bottom: 0, textStyle: {{ color: '#94a3b8' }} }} : undefined,
                grid: {{ left: '5%', right: '5%', bottom: isComp ? '15%' : '10%', top: '15%', containLabel: true }},
                xAxis: {{ type: 'category', data: data.yearly.years }},
                yAxis: {{ type: 'value', splitLine: {{ lineStyle: {{ color: '#334155' }} }} }},
                series: isComp ? 
                    Object.keys(data.yearly.series).map(cat => ({{
                        name: cat, type: 'bar', data: data.yearly.series[cat], itemStyle: {{ color: colors[cat], borderRadius: [4,4,0,0] }}
                    }})) :
                    [{{ type: 'bar', data: data.yearly.counts, itemStyle: {{ color: mainColor, borderRadius: [4,4,0,0] }} }}]
            }};
            yearlyChart.setOption(yearlyOpt, true);

            // 3. Ratings
            const ratingOpt = {{
                ...commonOptions,
                tooltip: {{ trigger: isComp ? 'axis' : 'item' }},
                title: {{ text: isComp ? '全局星级宽容度对比' : `${{tabId}}星级偏好画像`, textStyle: {{ color: '#f8fafc', fontSize: 16 }} }},
                legend: isComp ? {{ bottom: 0, textStyle: {{ color: '#94a3b8' }} }} : undefined,
                grid: isComp ? {{ left: '10%', right: '5%', bottom: '15%', top: '15%' }} : undefined,
                xAxis: isComp ? {{ type: 'category', data: data.ratings.stars, boundaryGap: false }} : undefined,
                yAxis: isComp ? {{ type: 'value', splitLine: {{ lineStyle: {{ color: '#334155' }} }} }} : undefined,
                series: isComp ? 
                    Object.keys(data.ratings.series).map(cat => ({{
                        name: cat, type: 'line', smooth: true, areaStyle: {{ opacity: 0.2 }}, data: data.ratings.series[cat], itemStyle: {{ color: colors[cat] }}
                    }})) :
                    [{{
                        type: 'pie', radius: ['40%', '70%'],
                        data: data.ratings.stars.map((star, i) => ({{ name: star, value: data.ratings.counts[i] }})).filter(x => x.value > 0),
                        itemStyle: {{ borderRadius: 8, borderColor: '#0f172a', borderWidth: 2 }}
                    }}]
            }};
            ratingChart.setOption(ratingOpt, true);

            // 4. Tags
            const tagNames = [...data.tags.names].reverse();
            const tagValues = [...data.tags.values].reverse();
            const tagOpt = {{
                ...commonOptions,
                title: {{ text: '核心关键词 Top 20', textStyle: {{ color: '#f8fafc', fontSize: 16 }} }},
                grid: {{ left: '5%', right: '5%', bottom: '5%', top: '15%', containLabel: true }},
                xAxis: {{ type: 'value', show: false }},
                yAxis: {{ type: 'category', data: tagNames, axisLine: {{ show: false }}, axisTick: {{ show: false }} }},
                series: [{{ 
                    type: 'bar', data: tagValues, 
                    label: {{ show: true, position: 'right', color: '#94a3b8' }},
                    itemStyle: {{ color: mainColor, borderRadius: [0,4,4,0] }} 
                }}]
            }};
            tagChart.setOption(tagOpt, true);

            // Category specific charts
            document.getElementById('genreCard').style.display = 'none';
            document.getElementById('performerCard').style.display = 'none';
            document.getElementById('authorCard').style.display = 'none';
            document.getElementById('directorCard').style.display = 'none';
            document.getElementById('countryCard').style.display = 'none';
            document.getElementById('releaseYearCard').style.display = 'none';

            if (tabId === '音乐' && data.genres && data.performers) {{
                document.getElementById('genreCard').style.display = 'block';
                document.getElementById('performerCard').style.display = 'block';
                
                genreChart.resize();
                performerChart.resize();
                
                const gNames = [...data.genres.names].reverse();
                const gVals = [...data.genres.values].reverse();
                genreChart.setOption({{
                    ...commonOptions,
                    title: {{ text: '最爱流派 Top 15', textStyle: {{ color: '#f8fafc', fontSize: 16 }} }},
                    grid: {{ left: '5%', right: '5%', bottom: '5%', top: '15%', containLabel: true }},
                    xAxis: {{ type: 'value', show: false }},
                    yAxis: {{ type: 'category', data: gNames, axisLine: {{ show: false }}, axisTick: {{ show: false }} }},
                    series: [{{ type: 'bar', data: gVals, label: {{ show: true, position: 'right', color: '#94a3b8' }}, itemStyle: {{ color: '#8b5cf6', borderRadius: [0,4,4,0] }} }}]
                }}, true);
                
                const pNames = [...data.performers.names].reverse();
                const pVals = [...data.performers.values].reverse();
                performerChart.setOption({{
                    ...commonOptions,
                    title: {{ text: '最爱表演者 Top 15', textStyle: {{ color: '#f8fafc', fontSize: 16 }} }},
                    grid: {{ left: '5%', right: '5%', bottom: '5%', top: '15%', containLabel: true }},
                    xAxis: {{ type: 'value', show: false }},
                    yAxis: {{ type: 'category', data: pNames, axisLine: {{ show: false }}, axisTick: {{ show: false }} }},
                    series: [{{ type: 'bar', data: pVals, label: {{ show: true, position: 'right', color: '#94a3b8' }}, itemStyle: {{ color: '#38bdf8', borderRadius: [0,4,4,0] }} }}]
                }}, true);
            }}

            if (tabId === '电影') {{
                if (data.genres) {{
                    document.getElementById('genreCard').style.display = 'block';
                    genreChart.resize();
                    const gNames = [...data.genres.names].reverse();
                    const gVals = [...data.genres.values].reverse();
                    genreChart.setOption({{
                        ...commonOptions,
                        title: {{ text: '最爱类型 Top 15', textStyle: {{ color: '#f8fafc', fontSize: 16 }} }},
                        grid: {{ left: '5%', right: '5%', bottom: '5%', top: '15%', containLabel: true }},
                        xAxis: {{ type: 'value', show: false }},
                        yAxis: {{ type: 'category', data: gNames, axisLine: {{ show: false }}, axisTick: {{ show: false }} }},
                        series: [{{ type: 'bar', data: gVals, label: {{ show: true, position: 'right', color: '#94a3b8' }}, itemStyle: {{ color: '#ef4444', borderRadius: [0,4,4,0] }} }}]
                    }}, true);
                }}

                if (data.directors) {{
                    document.getElementById('directorCard').style.display = 'block';
                    directorChart.resize();
                    const dNames = [...data.directors.names].reverse();
                    const dVals = [...data.directors.values].reverse();
                    directorChart.setOption({{
                        ...commonOptions,
                        title: {{ text: '最爱导演 Top 15', textStyle: {{ color: '#f8fafc', fontSize: 16 }} }},
                        grid: {{ left: '5%', right: '5%', bottom: '5%', top: '15%', containLabel: true }},
                        xAxis: {{ type: 'value', show: false }},
                        yAxis: {{ type: 'category', data: dNames, axisLine: {{ show: false }}, axisTick: {{ show: false }} }},
                        series: [{{ type: 'bar', data: dVals, label: {{ show: true, position: 'right', color: '#94a3b8' }}, itemStyle: {{ color: '#f59e0b', borderRadius: [0,4,4,0] }} }}]
                    }}, true);
                }}

                if (data.countries) {{
                    document.getElementById('countryCard').style.display = 'block';
                    countryChart.resize();
                    const cNames = [...data.countries.names].reverse();
                    const cVals = [...data.countries.values].reverse();
                    countryChart.setOption({{
                        ...commonOptions,
                        title: {{ text: '制片国家/地区 Top 15', textStyle: {{ color: '#f8fafc', fontSize: 16 }} }},
                        grid: {{ left: '5%', right: '5%', bottom: '5%', top: '15%', containLabel: true }},
                        xAxis: {{ type: 'value', show: false }},
                        yAxis: {{ type: 'category', data: cNames, axisLine: {{ show: false }}, axisTick: {{ show: false }} }},
                        series: [{{ type: 'bar', data: cVals, label: {{ show: true, position: 'right', color: '#94a3b8' }}, itemStyle: {{ color: '#3b82f6', borderRadius: [0,4,4,0] }} }}]
                    }}, true);
                }}
            }}

            if (tabId === '图书' && data.authors) {{
                document.getElementById('authorCard').style.display = 'block';
                authorChart.resize();
                
                const aNames = [...data.authors.names].reverse();
                const aVals = [...data.authors.values].reverse();
                authorChart.setOption({{
                    ...commonOptions,
                    title: {{ text: '最爱作者 Top 15', textStyle: {{ color: '#f8fafc', fontSize: 16 }} }},
                    grid: {{ left: '5%', right: '5%', bottom: '5%', top: '15%', containLabel: true }},
                    xAxis: {{ type: 'value', show: false }},
                    yAxis: {{ type: 'category', data: aNames, axisLine: {{ show: false }}, axisTick: {{ show: false }} }},
                    series: [{{ type: 'bar', data: aVals, label: {{ show: true, position: 'right', color: '#94a3b8' }}, itemStyle: {{ color: '#10b981', borderRadius: [0,4,4,0] }} }}]
                }}, true);
            }}

            if ((tabId === '音乐' || tabId === '图书' || tabId === '电影') && data.release_yearly) {{
                document.getElementById('releaseYearCard').style.display = 'block';
                releaseYearChart.resize();
                
                releaseYearChart.setOption({{
                    ...commonOptions,
                    title: {{ text: '按出版/发行年份统计', textStyle: {{ color: '#f8fafc', fontSize: 16 }} }},
                    grid: {{ left: '5%', right: '5%', bottom: '15%', top: '15%', containLabel: true }},
                    xAxis: {{ type: 'category', data: data.release_yearly.years }},
                    yAxis: {{ type: 'value', splitLine: {{ lineStyle: {{ color: '#334155' }} }} }},
                    dataZoom: [{{ type: 'inside', start: 0, end: 100 }}, {{ type: 'slider', bottom: 0, textStyle: {{ color: '#94a3b8' }} }}],
                    series: [{{ type: 'bar', data: data.release_yearly.counts, itemStyle: {{ color: mainColor, borderRadius: [4,4,0,0] }} }}]
                }}, true);
            }}

            // 6. Timeline
            const timelineOpt = {{
                ...commonOptions,
                title: {{ text: isComp ? '平台综合活跃时间轴' : `${{tabId}}标记活动记录线`, textStyle: {{ color: '#f8fafc', fontSize: 16 }} }},
                legend: isComp ? {{ top: 0, right: 0, textStyle: {{ color: '#94a3b8' }} }} : undefined,
                grid: {{ left: '5%', right: '2%', bottom: '10%', top: '15%', containLabel: true }},
                xAxis: {{ type: 'category', data: data.timeline.months, boundaryGap: false }},
                yAxis: {{ type: 'value', splitLine: {{ lineStyle: {{ color: '#334155' }} }} }},
                dataZoom: [{{ type: 'inside', start: 0, end: 100 }}, {{ type: 'slider', bottom: 0, textStyle: {{ color: '#94a3b8' }} }}],
                series: isComp ? 
                    Object.keys(data.timeline.series).map(cat => ({{
                        name: cat, type: 'line', smooth: true, symbol: 'none', data: data.timeline.series[cat], itemStyle: {{ color: colors[cat] }}, lineStyle: {{ width: 3 }}
                    }})) :
                    [{{ type: 'line', smooth: true, symbol: 'none', data: data.timeline.counts, itemStyle: {{ color: mainColor }}, areaStyle: {{ opacity: 0.2 }}, lineStyle: {{ width: 3 }} }}]
            }};
            timelineChart.setOption(timelineOpt, true);
        }}

        // Init with comprehensive
        document.querySelector('.tab-btn').click();

        window.addEventListener('resize', () => {{
            overviewChart.resize();
            yearlyChart.resize();
            ratingChart.resize();
            tagChart.resize();
            genreChart.resize();
            performerChart.resize();
            authorChart.resize();
            directorChart.resize();
            countryChart.resize();
            releaseYearChart.resize();
            timelineChart.resize();
        }});
    </script>
</body>
</html>
"""
    output_path = Path("exports/latest/stats.html")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_template)
    print(f"Stats page generated successfully at: {output_path.absolute()}")

if __name__ == "__main__":
    stats_json = process_data()
    generate_html(stats_json)
