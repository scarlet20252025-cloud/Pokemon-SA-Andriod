"""Translate the MQS quest data (Plugins/MQS/004_Quest_Data.rb).

Values are unique quoted strings, so replacing the quoted literal is safe:
longer strings such as "Oak Challenge: Route 1" do not match "\"Route 1\"".
Placeholders (XXX, ???, "  ") are left untouched.
"""
import io
import shutil
import sys

PATH = r"E:/Games/RPG/心灵与身体/extracted/心灵与身体机翻/Plugins/MQS/004_Quest_Data.rb"
BAK = PATH + ".bak-zh"

T = {
    "Corrupt the World": "腐化世界",
    "Giratina": "骑拉帝纳",
    "Travel to Viridian City": "前往常磐市",
    "Challenge the Gym in Pewter City": "挑战深灰市道馆",
    "Challenge the Gym in Cerulean City!": "挑战华蓝市道馆！",
    "Viridian City": "常磐市",
    "Pewter City": "深灰市",
    "TO BE CONTINUED": "未完待续",
    "Release your Mistress from the Distortion World": "把女主人从扭曲世界解救出来",
    "Power, money, and sex.": "力量、金钱，还有美色。",
    "Package Delivery": "包裹运送",
    "Pokemon Mart Clerk": "宝可梦商店店员",
    "That didn't work?!": "这招不管用？！",
    "Pallet Town PKMN Lab": "真新镇宝可梦研究所",
    "Deliver Sada's Package!": "把莎达博士的包裹送到！",
    "Isn't a nice action a reward in itself?": "善行本身不就是回报吗？",
    "Fuggedaboutit!": "别想那么多！",
    "Mistress": "女主人",
    "Investigate the Forest!": "调查森林！",
    "Seriously... Investigate the Forest!": "说真的……去调查森林！",
    "Viridian Forest": "常磐森林",
    "Still Viridian Forest": "还是常磐森林",
    "Can't yous see we're makin' moves 'ere?": "看不出我们在这儿搞事情吗？",
    "Gabagool": "意大利冷切肉",
    "Ugh, fuckin' PRUDES.": "呃，真是一群死正经。",
    "Check out Diglett's Tunnel": "去地鼠隧道看看",
    "People seem to be vanishing around the Tunnel...": "隧道附近似乎有人在消失……",
    "A really slutty choker necklace": "一条很惹眼的颈链",
    "Out of this World": "天外来客",
    "Professor M": "M博士",
    "Track down the Ice Type Gym Leader": "追踪冰系道馆馆主",
    "Azure Town": "蔚蓝镇",
    "Professor M mentioned 'ALIEN HYPNOSIS.' Good enough.": "M博士提到了『外星催眠』。够用了。",
    "A handful of cool rocks, probably.": "大概是一把很酷的石头。",
    "I know what I'm about, Son.": "我很清楚自己在干什么，孩子。",
    "Ranger Corps": "护林员队",
    "Defeat Froslass": "击败雪妖女",
    "Azure Town Mines": "蔚蓝镇矿洞",
    "You heard 'Ghost Type' - that's good enough for you.": "你听到『幽灵属性』了——对你来说就够了。",
    "Ice, Ice, and Babes.": "冰、冰，还有妹子。",
    "Target: Leaf": "目标：叶子",
    "You'll run into her!": "你会遇到她的！",
    "Leaf is challenging the Minor Circuit!": "叶子正在挑战小型赛事！",
    "NOT IN THE GAME YET": "游戏里还没做",
    "Kanto": "关都",
    "Corrupt and enslave Leaf": "腐化并奴役叶子",
    "Leaf": "叶子",
    "Target: Sada": "目标：莎达",
    "Control or Possess Sada.": "控制或附身莎达。",
    "She's... a robot? What now?": "她是……机器人？现在怎么办？",
    "Pallet Town (Hunt)": "真新镇（狩猎）",
    "Corrupt and enslave Sada": "腐化并奴役莎达",
    "Sada": "莎达",
    "Target: Lillie": "目标：莉莉艾",
    "She was cute... I'll keep an eye out for her.": "她很可爱……我会留意她的。",
    "Complete 'Fuggedaboutit!'": "完成『别想那么多！』",
    "Continue your journey.": "继续你的旅程。",
    "Wait for an opportunity.": "等待机会。",
    "Mt. Moon": "月见山",
    "Corrupt and enslave Lillie": "腐化并奴役莉莉艾",
    "Lillie": "莉莉艾",
    "Target: Roxanne": "目标：杜娟",
    "My starter was ineffective...": "我的初始宝可梦不起作用……",
    "I have the Deoxys Core...": "我有代欧奇希斯核心……",
    "No More Content": "暂无更多内容",
    "Continue your journey!": "继续你的旅程！",
    "Roxanne's Home": "杜娟的家",
    "Corrupt and enslave Roxanne": "腐化并奴役杜娟",
    "Roxanne": "杜娟",
    "Target: Serena": "目标：瑟蕾娜",
    "Somebody is sniffing around.": "有人在四处打探。",
    "She mentioned Azure Town...": "她提到了蔚蓝镇……",
    "Corrupt and enslave Serena": "腐化并奴役瑟蕾娜",
    "Serena": "瑟蕾娜",
    "Oak Challenge: Route 1": "大木挑战：1号道路",
    "Oak Scholar": "大木学者",
    "Catch 'em all on Route 1!": "在1号道路收服所有宝可梦！",
    "Route 1": "1号道路",
    "Record all the Pokémon on Route 1!": "记录1号道路上的所有宝可梦！",
    "Something totally worth it": "绝对值得的东西",
    "Oak Challenge: Route 2": "大木挑战：2号道路",
    "Catch 'em all on Route 2": "在2号道路收服所有宝可梦",
    "Route 2": "2号道路",
    "Record all the Pokémon on Route 2!": "记录2号道路上的所有宝可梦！",
    "Oak Challenge: Route 22": "大木挑战：22号道路",
    "Catch 'em all on Route 22": "在22号道路收服所有宝可梦",
    "Route 22": "22号道路",
    "Record all the Pokémon on Route 22!": "记录22号道路上的所有宝可梦！",
    "Oak Challenge: Viridian Forest": "大木挑战：常磐森林",
    "Catch 'em all in Viridian Forest": "在常磐森林收服所有宝可梦",
    "Record all the Pokémon in Viridian Forest!": "记录常磐森林里的所有宝可梦！",
    "Oak Challenge: Route 3": "大木挑战：3号道路",
    "Catch 'em all on Route 3!": "在3号道路收服所有宝可梦！",
    "Route 3": "3号道路",
    "Record all the Pokémon on Route 3!": "记录3号道路上的所有宝可梦！",
    "Oak Challenge: Mt. Moon": "大木挑战：月见山",
    "Catch 'em all in Mt. Moon!": "在月见山收服所有宝可梦！",
    "Mt. Moon Chasm": "月见山裂谷",
    "Record all the Pokémon living in the Chasm!": "记录裂谷里的所有宝可梦！",
    "Oak Challenge: Chimney Rock": "大木挑战：烟囱岩",
    "Catch 'em all in Chimney Rock!": "在烟囱岩收服所有宝可梦！",
    "Chimney Rock": "烟囱岩",
    "Record all the Pokémon in Chimney Rock!": "记录烟囱岩的所有宝可梦！",
    "Oak Challenge: Pewter City": "大木挑战：深灰市",
    "Catch 'em all in and around Pewter City!": "在深灰市内外收服所有宝可梦！",
    "Pewter City, Diglett's Tunnel": "深灰市、地鼠隧道",
    "Record all the Pokémon living around the city!": "记录城市周围的所有宝可梦！",
    "Catch 'em all on Mt. Moon!": "在月见山收服所有宝可梦！",
    "Record all the Pokémon living around Mt. Moon!": "记录月见山周围的所有宝可梦！",
}


def main():
    text = io.open(PATH, encoding="utf-8", newline=None).read()
    if not shutil.os.path.exists(BAK):
        shutil.copy2(PATH, BAK)
    hits = 0
    for en, zh in sorted(T.items(), key=lambda kv: -len(kv[0])):
        needle = '"%s"' % en
        if needle in text:
            hits += text.count(needle)
            text = text.replace(needle, '"%s"' % zh)
    io.open(PATH, "w", encoding="utf-8", newline="").write(text)
    print("replaced", hits, "of", len(T))
    return 0


if __name__ == "__main__":
    sys.exit(main())
