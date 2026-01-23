# 篆文字体

江湖语 v6.0 支持使用**真正的篆文字体**渲染可视化。

## 推荐字体：崇羲篆体

- **依据**：《说文解字》小篆  
- **授权**：CC-BY-ND-3.0-TW，可免费商用  
- **来源**： [小學堂・崇羲篆體](https://xiaoxue.iis.sinica.edu.tw/chongxi/)

## 使用方式

1. 下载崇羲篆体 TTF，放入本目录  
2. 命名为 `ChongxiSeal.ttf` 或 `崇羲篆體.ttf`  
3. 在代码中调用 `jianghu_lang_v6.render_seal_image(protocol)` 即可生成篆文 PNG

## 可选字体

- 全字庫說文解字（台湾 CNS11643）  
- 其他支持小篆的 TTF 均可，指定 `font_path` 即可  

## 字符集

`seal_script_chars` 使用 64 个 CJK 汉字（一二三四五… 天土地人金木水火土… 江湖道德…），  
这些字在崇羲篆体等字体中均有对应小篆字形。
