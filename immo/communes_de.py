"""Positions des communes allemandes à moins de 40 km du Luxembourg (code postal, commune, latitude, longitude).

Le géocodage en ligne situe mal ces communes quand on écrit l'adresse en français.
Source : GeoNames (licence CC BY 4.0), via github.com/zauberware/postal-codes-json-xml-csv.
"""
from . import communes

_LISTE = """
54187|Agentur für Arbeit Trier|49.7708|6.6704
54189|Westnetz GmbH Zentraler Rechnungseingang|49.7487|6.6187
54190|Deutsche Post AG Niederlassung BRIEF Trier|49.7986|6.693
54286|Universität Trier|49.7457|6.6884
54287|Deutsche Post AG SNL Einkauf Service Center Einkauf|49.759|6.65
54287|Deutsche Post AG SNL Fuhrparkmanagement Einkauf Transportleistungen|49.759|6.65
54287|Deutsche Post AG SNL Gehaltsabrechnung/ Tarifkanzlei Abt. Personalzahlungen ZUS|49.759|6.65
54287|Deutsche Post AG SNL IT-Systeme EXPRESS AE Marketing, Vertrieb EXPRESS|49.759|6.65
54287|Deutsche Telekom Niederlassung Trier|49.7643|6.6554
54287|Postbeamtenkrankenkasse Bezirksstelle Koblenz|49.7613|6.6468
54290|Trier|49.7537|6.6393
54292|Trier|49.7728|6.6645
54293|Trier|49.75|6.6333
54294|Trier|49.744|6.6188
54295|Trier|49.75|6.6333
54296|Trier|49.75|6.6333
54298|Aach|49.7833|6.6
54298|Eisenach|49.85|6.5167
54298|Gilzem|49.8667|6.5167
54298|Greimerath|49.5616|6.6837
54298|Igel|49.7103|6.555
54298|Orenhofen|49.9|6.65
54298|Welschbillig|49.85|6.5667
54306|Kordel|49.8333|6.6333
54308|Langsur|49.7244|6.4991
54309|Newel|49.8124|6.583
54310|Menningen|49.8333|6.4833
54310|Minden|49.8333|6.4667
54310|Ralingen an der Sauer|49.8167|6.5
54311|Trierweiler|49.7623|6.5599
54313|Zemmer|49.9|6.7
54314|Baldringen|49.6167|6.6833
54314|Hentern|49.6167|6.7
54314|Paschel|49.6333|6.6833
54314|Schömerich|49.6333|6.7
54314|Vierherrenborn|49.6|6.6667
54314|Zerf|49.6|6.6833
54316|Bonerath|49.6833|6.7667
54316|Franzenheim|49.6833|6.6833
54316|Hinzenburg|49.6667|6.7333
54316|Hockweiler|49.7031|6.6921
54316|Holzerath|49.6795|6.7607
54316|Lampaden|49.65|6.7
54316|Ollmuth|49.6667|6.7167
54316|Pluwig|49.6898|6.7124
54316|Schöndorf|49.6776|6.7432
54317|Farschweiler|49.7167|6.8167
54317|Gusterath|49.7|6.7167
54317|Gutweiler|49.7167|6.7333
54317|Herl|49.7333|6.8167
54317|Kasel|49.7617|6.7322
54317|Korlingen|49.7271|6.7247
54317|Lorscheid|49.7333|6.85
54317|Morscheid|49.7333|6.75
54317|Osburg|49.7167|6.7833
54317|Riveris|49.7167|6.7667
54317|Sommerau|49.7167|6.7333
54317|Thomm|49.7414|6.8049
54318|Mertesdorf|49.7721|6.7329
54320|Waldrach|49.7462|6.7454
54329|Konz|49.7005|6.5765
54331|Oberbillig|49.7094|6.5066
54331|Pellingen|49.6755|6.6708
54332|Wasserliesch|49.7074|6.5394
54338|Longen|49.8|6.7833
54338|Schweich|49.8221|6.7526
54340|Bekond|49.85|6.8
54340|Detzem|49.8167|6.85
54340|Ensch|49.8333|6.8333
54340|Klüsserath|49.845|6.8509
54340|Köwerich|49.8333|6.8833
54340|Leiwen|49.8167|6.8833
54340|Longuich|49.8084|6.7683
54340|Naurath (Eifel)|49.8833|6.75
54340|Pölich|49.8|6.85
54340|Riol|49.793|6.7921
54340|Schleich|49.8167|6.8333
54340|Thörnich|49.8333|6.8333
54341|Fell|49.7667|6.7833
54343|Föhren|49.8593|6.7648
54344|Kenn|49.8|6.7167
54346|Mehring|49.8|6.8333
54347|Neumagen-Dhron|49.8555|6.8978
54349|Trittenheim|49.8247|6.8993
54411|Deuselbach|49.75|7.05
54411|Hermeskeil|49.6553|6.9441
54411|Rorodt|49.7667|7.05
54413|Bescheid|49.75|6.8833
54413|Beuren (Hochwald)|49.7333|6.9167
54413|Damflos|49.6667|6.9833
54413|Geisfeld|49.7167|6.95
54413|Grimburg|49.6167|6.8833
54413|Gusenburg|49.6333|6.9
54413|Rascheid|49.7167|6.9333
54421|Hinzert-Pölert|49.7|6.9
54421|Reinsfeld|49.6833|6.8833
54422|Neuhütten|49.6427|7.015
54422|Züsch|49.65|7.0
54424|Burtscheid|49.7333|6.95
54424|Etgert|49.7788|7.0212
54424|Gielert|49.7746|7.0034
54424|Lückenburg|49.7333|6.9667
54424|Thalfang|49.75|7.0
54426|Berglicht|49.7874|6.9658
54426|Breit|49.7756|6.9056
54426|Büdlich|49.7833|6.9
54426|Dhronecken|49.7167|6.9833
54426|Gräfendhron|49.8|7.0
54426|Heidenburg|49.8|6.9167
54426|Hilscheid|49.7333|7.0
54426|Immert|49.7667|7.0167
54426|Malborn|49.7167|6.9833
54426|Merschbach|49.8|7.0
54426|Naurath|49.7598|6.8826
54426|Neunkirchen|49.75|6.95
54426|Schönberg|49.7667|6.9167
54426|Talling|49.7667|6.95
54427|Kell am See|49.6331|6.8222
54429|Heddert|49.65|6.75
54429|Mandern|49.6|6.7667
54429|Schillingen|49.6333|6.7833
54429|Waldweiler|49.6167|6.8
54439|Fisch|49.6167|6.4833
54439|Merzkirchen|49.5833|6.4833
54439|Palzem|49.5667|6.3667
54439|Saarburg|49.6064|6.5437
54441|Ayl|49.6333|6.55
54441|Kanzem|49.6667|6.5783
54441|Kastel-Staadt|49.5667|6.5667
54441|Kirf|49.55|6.4833
54441|Mannebach|49.6333|6.5167
54441|Ockfen|49.6167|6.5833
54441|Schoden|49.6333|6.5833
54441|Taben-Rodt|49.55|6.5833
54441|Temmels|49.6889|6.4654
54441|Trassem|49.5785|6.5254
54441|Wawern|49.65|6.55
54441|Wellen|49.6667|6.4333
54450|Freudenburg|49.5435|6.5329
54451|Irsch|49.6049|6.5955
54453|Nittel|49.65|6.45
54455|Serrig|49.5752|6.5745
54456|Onsdorf|49.65|6.4833
54456|Tawern|49.6667|6.5167
54457|Wincheringen|49.609|6.426
54459|Wiltingen|49.6592|6.5926
54472|Brauneberg|49.9058|6.9813
54472|Burgen|49.8833|7.0
54487|Wintrich|49.8833|6.95
54497|Horath|49.8109|6.9859
54498|Piesport|49.8864|6.9165
54516|Wittlich|49.986|6.8931
54518|Altrich|49.957|6.9122
54518|Arenrath|49.95|6.7333
54518|Bergweiler|49.9667|6.8167
54518|Binsfeld|49.9667|6.7167
54518|Bruch|49.9569|6.7817
54518|Dodenburg|49.9167|6.7833
54518|Dreis|49.9409|6.8184
54518|Esch|49.9|6.85
54518|Gladbach|49.9333|6.7667
54518|Heckenmünster|49.9|6.7833
54518|Heidweiler|49.9167|6.75
54518|Hupperath|50.0|6.8333
54518|Kesten|49.9|6.95
54518|Minderlittgen|50.0167|6.8333
54518|Minheim|49.8649|6.9369
54518|Niersbach|49.9402|6.7408
54518|Osann-Monzel|49.9167|6.95
54518|Platten|49.9516|6.9531
54518|Plein|50.0333|6.8667
54518|Rivenich|49.8758|6.8452
54518|Sehlem|49.9|6.8333
54523|Dierscheid|49.9|6.75
54523|Hetzerath|49.8833|6.8167
54524|Klausen|49.9|6.8833
54526|Landscheid|49.9833|6.7667
54528|Salmtal|49.9333|6.85
54529|Spangdahlem|49.9833|6.6833
54531|Meerfeld|50.0942|6.7565
54533|Bettenfeld|50.085|6.7601
54533|Eisenschmitt|50.0442|6.723
54533|Gipperath|50.0333|6.8667
54533|Gransdorf|50.0167|6.6833
54533|Oberkail|50.0333|6.6833
54533|Schwarzenborn|50.0333|6.7167
54534|Großlittgen|50.0279|6.7986
54534|Karl|50.05|6.8
54534|Musweiler|50.0167|6.8
54534|Schladt|50.0333|6.8333
54567|Gerolsteiner Brunnen GmbH & Co. KG|50.2409|6.66
54567|Rocky Venture Capital GmbH|50.2409|6.66
54568|Gerolstein|50.2222|6.6598
54570|Densborn|50.1221|6.6007
54570|Deudesfeld|50.1026|6.7308
54570|Kalenborn-Scheuern|50.25|6.6
54570|Meisburg|50.1167|6.6833
54570|Mürlenbach|50.15|6.6
54570|Salm|50.1529|6.6906
54574|Birresborn|50.1833|6.6333
54574|Kopp|50.1833|6.5833
54578|Basberg|50.3|6.6
54578|Oberbettingen|50.2833|6.6333
54584|Gönnersdorf|50.3333|6.6
54584|Jünkerath|50.3441|6.5814
54586|Schüller|50.3333|6.5833
54587|Birgel|50.3167|6.6167
54587|Lissendorf|50.3167|6.6
54589|Kerschenbach|50.35|6.5
54589|Stadtkyll|50.35|6.5333
54595|Gondenbrett|50.2333|6.4167
54595|Orlenbach|50.1667|6.3833
54595|Pittenbach|50.1833|6.35
54595|Prüm|50.2078|6.4202
54595|Watzerath|50.1833|6.3667
54595|Weinsheim|50.2333|6.4667
54597|Auw bei Prüm|50.3|6.3333
54597|Balesfeld|50.1|6.5333
54597|Burbach|50.1075|6.5182
54597|Duppach|50.2667|6.5667
54597|Euscheid|50.1333|6.3
54597|Feuerscheid|50.1|6.45
54597|Fleringen|50.2167|6.5
54597|Habscheid|50.1833|6.2667
54597|Hersdorf|50.1667|6.5167
54597|Kinzenburg|50.1167|6.35
54597|Kleinlangenfeld|50.2667|6.4833
54597|Lascheid|50.1167|6.4167
54597|Lierfeld|50.1333|6.3667
54597|Lünebach|50.1333|6.35
54597|Masthorn|50.15|6.3
54597|Matzerath|50.15|6.3833
54597|Merlscheid|50.1333|6.35
54597|Neuendorf|50.2833|6.4667
54597|Neuheilenbach|50.1167|6.5667
54597|Olzheim|50.2723|6.4551
54597|Ormont|50.3262|6.4424
54597|Plütscheid|50.0833|6.4167
54597|Pronsfeld|50.1598|6.3404
54597|Reuth|50.3|6.4833
54597|Rommersheim|50.2|6.45
54597|Roth|50.3093|6.3835
54597|Schwirzheim|50.2333|6.5333
54597|Seiwerath|50.15|6.5
54597|Steffeln|50.2833|6.5667
54597|Strickscheid|50.1333|6.3167
54597|Wallersheim|50.2032|6.5278
54608|Bleialf|50.2333|6.2833
54608|Brandscheid|50.2201|6.3085
54608|Buchet|50.2333|6.3167
54608|Großlangenfeld|50.2167|6.25
54608|Mützenich|50.25|6.2667
54608|Oberlascheid|50.25|6.3
54608|Sellerich|50.2333|6.3667
54608|Winterscheid|50.2333|6.25
54610|Büdesheim|50.2167|6.55
54611|Hallschlag|50.3544|6.4382
54611|Scheid|50.3591|6.4218
54612|Lasel|50.1167|6.4667
54612|Nimshuscheid|50.1|6.4833
54612|Wawern|50.1167|6.4833
54614|Dingdorf|50.15|6.4333
54614|Giesdorf|50.1833|6.45
54614|Heisdorf|50.1333|6.4333
54614|Niederlauch|50.1667|6.4333
54614|Nimsreuland|50.1333|6.45
54614|Oberlauch|50.1667|6.4167
54614|Schönecken|50.1591|6.4682
54614|Winringen|50.15|6.4167
54616|Winterspelt|50.2167|6.2167
54617|Harspelt|50.1333|6.1667
54617|Lützkampen|50.15|6.1833
54617|Sevenig (Our)|50.1167|6.1667
54619|Eschfeld|50.1167|6.2
54619|Großkampenberg|50.15|6.2
54619|Heckhuscheid|50.1788|6.2226
54619|Herzfeld|50.1333|6.2167
54619|Kesfeld|50.15|6.2333
54619|Leidenborn|50.1333|6.2167
54619|Lichtenborn|50.1167|6.3
54619|Reiff|50.1|6.2
54619|Roscheid|50.1167|6.1833
54619|Sengerich|50.1167|6.2167
54619|Üttfeld|50.1333|6.25
54634|Birtlingen|49.95|6.4833
54634|Bitburg|49.9679|6.5273
54634|Metterich|49.98|6.5894
54634|Niederstedem|49.9333|6.5
54634|Oberstedem|49.9333|6.5167
54636|Altscheid|50.0167|6.4
54636|Baustert|49.978|6.3898
54636|Bickendorf|50.0333|6.5
54636|Biersdorf|50.0148|6.4509
54636|Brecht|49.9833|6.4333
54636|Dahlem|49.9167|6.6
54636|Dockendorf|49.9167|6.4667
54636|Echtershausen|50.0167|6.4167
54636|Ehlenz|50.0404|6.4712
54636|Eßlingen|49.9156|6.5274
54636|Feilsdorf|49.9833|6.4167
54636|Fließem|50.0235|6.5415
54636|Hamm|50.0167|6.4167
54636|Heilenbach|50.0667|6.4667
54636|Hütterscheid|50.0|6.3833
54636|Hüttingen an der Kyll|49.9667|6.5833
54636|Idenheim|49.9|6.5667
54636|Idesheim|49.8755|6.5754
54636|Ingendorf|49.9333|6.45
54636|Ließem|50.0333|6.4833
54636|Meckel|49.8898|6.5171
54636|Messerich|49.9333|6.4833
54636|Mülbach|49.9688|6.4047
54636|Nattenheim|50.0167|6.5167
54636|Niederweiler|50.0333|6.45
54636|Oberweiler|50.05|6.45
54636|Oberweis|49.9667|6.4167
54636|Rittersdorf|50.0|6.5
54636|Röhl|49.9333|6.5833
54636|Scharfbillig|49.9323|6.5552
54636|Schleid|50.0667|6.4833
54636|Seffern|50.0667|6.5
54636|Sefferweich|50.0667|6.5167
54636|Sülm|49.9167|6.5667
54636|Trimport|49.9167|6.5833
54636|Weidingen|50.0167|6.3833
54636|Wiersdorf|50.0|6.45
54636|Wißmannsdorf|49.9833|6.45
54636|Wolsfeld|49.907|6.466
54646|Bettingen|49.9421|6.4016
54646|Brimingen|49.9697|6.3637
54646|Burg|49.9667|6.35
54646|Enzen|49.9167|6.3667
54646|Halsdorf|49.9333|6.3667
54646|Hisel|49.9631|6.374
54646|Niehl|49.9577|6.3552
54646|Olsdorf|49.9535|6.3822
54646|Stockem|49.9333|6.3833
54646|Wettlingen|49.9333|6.4
54647|Dudeldorf|49.9749|6.6372
54647|Gondorf|49.9667|6.6167
54647|Pickließem|49.9917|6.646
54649|Dackscheid|50.1167|6.3833
54649|Eilscheid|50.1333|6.3833
54649|Hargarten|50.1|6.4
54649|Lambertsberg|50.0833|6.3833
54649|Lauperath|50.0833|6.3333
54649|Manderscheid|50.1|6.35
54649|Mauel|50.0667|6.4
54649|Niederpierscheid|50.0833|6.3667
54649|Oberpierscheid|50.0667|6.3667
54649|Pintesfeld|50.1167|6.3667
54649|Waxweiler|50.0926|6.363
54655|Etteldorf|50.0333|6.5667
54655|Kyllburg|50.0386|6.5948
54655|Kyllburgweiler|50.05|6.6167
54655|Malberg|50.05|6.5833
54655|Malbergweich|50.0553|6.5539
54655|Orsfeld|50.0333|6.6167
54655|Sankt Thomas|50.0667|6.6
54655|Seinsfeld|50.05|6.65
54655|Steinborn|50.0667|6.6333
54655|Usch|50.1|6.6
54655|Wilsecker|50.0167|6.5833
54655|Zendscheid|50.1|6.6
54657|Badem|50.0|6.6167
54657|Gindorf|50.0167|6.65
54657|Neidenbach|50.1|6.55
54662|Beilingen|49.95|6.6667
54662|Herforst|49.95|6.7
54662|Philippsheim|49.95|6.6333
54662|Speicher|49.9333|6.6333
54664|Auw an der Kyll|49.9|6.6167
54664|Hosten|49.9|6.6167
54664|Preist|49.9066|6.6317
54666|Irrel|49.8454|6.457
54668|Alsdorf|49.8883|6.4682
54668|Echternacherbrück|49.8167|6.4333
54668|Ernzen|49.8427|6.4244
54668|Ferschweiler|49.8667|6.4
54668|Holsthum|49.8935|6.4128
54668|Kaschenbach|49.8761|6.4799
54668|Niederweis|49.87|6.4672
54668|Peffingen|49.9|6.4
54668|Prümzurlay|49.8667|6.4333
54668|Schankweiler|49.9|6.3833
54669|Bollendorf|49.8527|6.3579
54673|Ammeldingen bei Neuerburg|50.05|6.2833
54673|Bauler|49.9667|6.2
54673|Berkoth|50.0442|6.3399
54673|Berscheid|49.9833|6.2333
54673|Burscheid|50.0374|6.3525
54673|Dauwelshausen|50.0|6.1833
54673|Emmelbaum|50.05|6.2667
54673|Gemünd|49.9833|6.1667
54673|Heilbach|50.05|6.2833
54673|Herbstmühle|50.0|6.2167
54673|Hütten|50.0167|6.25
54673|Karlshausen|50.0238|6.2282
54673|Keppeshausen|49.9667|6.1667
54673|Koxhausen|49.9833|6.2333
54673|Krautscheid|50.0667|6.3333
54673|Leimbach|50.0167|6.25
54673|Muxerath|49.9833|6.2667
54673|Nasingen|49.9667|6.25
54673|Neuerburg|50.0127|6.2931
54673|Plascheid|50.0333|6.2833
54673|Rodershausen|49.9833|6.2
54673|Scheitenkorb|50.0167|6.2
54673|Scheuern|50.0167|6.3
54673|Sevenig|50.0215|6.1892
54673|Uppershausen|50.0333|6.3167
54673|Waldhof-Falkenstein|49.9667|6.1833
54673|Zweifelscheid|50.0333|6.25
54675|Ammeldingen an der Our|49.9|6.25
54675|Biesdorf|49.8833|6.3
54675|Fischbach-Oberraden|50.0|6.3333
54675|Geichlingen|49.95|6.2667
54675|Gentingen|49.9|6.2333
54675|Hommerdingen|49.9167|6.3167
54675|Hüttingen|49.9304|6.2971
54675|Kruchten|49.9|6.3167
54675|Körperich|49.9245|6.2597
54675|Lahr|49.9333|6.2833
54675|Mettendorf|49.9478|6.33
54675|Niedergeckler|49.9667|6.3
54675|Niederraden|49.9833|6.3167
54675|Nusbaum|49.9167|6.35
54675|Obergeckler|49.9667|6.3
54675|Roth an der Our|49.9167|6.2167
54675|Sinspelt|49.9726|6.3182
54675|Utscheid|50.0|6.35
54675|Wallendorf|49.8761|6.2891
54687|Arzfeld|50.0896|6.2707
54689|Affler|50.0167|6.15
54689|Dahnen|50.0667|6.15
54689|Daleiden|50.07|6.1836
54689|Dasburg|50.05|6.1333
54689|Irrhausen|50.0667|6.2
54689|Jucken|50.05|6.2333
54689|Kickeshausen|50.0667|6.25
54689|Olmscheid|50.0667|6.2167
54689|Preischeid|50.0333|6.15
54689|Reipeldingen|50.0833|6.1833
54689|Übereisenbach|50.0|6.15
66359|Bous|49.2773|6.8013
66620|Nonnweiler|49.6076|6.9699
66661|Assist Heimpflege-Bedarf GmbH|49.4651|6.6151
66663|Merzig|49.4433|6.6387
66679|Losheim am See|49.5181|6.735
66687|Wadern|49.5412|6.8877
66693|Mettlach|49.4936|6.5969
66701|Beckingen|49.4|6.7
66706|Perl|49.4717|6.3813
66709|Weiskirchen|49.55|6.8167
66738|Bundeszentralamt für Steuern Dienstsitz Saarlouis|49.3257|6.7483
66740|Saarlouis|49.3137|6.7515
66763|Dillingen|49.3556|6.7278
66773|Schwalbach|49.3|6.8167
66780|Rehlingen-Siersburg|49.3756|6.6844
66787|Wadgassen|49.2667|6.7833
66793|Saarwellingen|49.3543|6.8049
66798|Wallerfangen|49.3275|6.711
66802|Überherrn|49.2419|6.6984
66806|Ensdorf|49.3|6.7833
66809|Nalbach|49.3833|6.7833
66839|Schmelz|49.4333|6.85
"""

_LIGNES = [(cp, communes.normaliser(nom), float(lat), float(lon))
           for cp, nom, lat, lon in (x.split("|") for x in _LISTE.strip().splitlines())]


def position(commune, code_postal=""):
    """(lat, lon) d'une commune allemande proche de la frontière, ou None."""
    nom, cp = communes.normaliser(commune or ""), str(code_postal or "").strip()

    def correspond(n):
        return bool(nom) and (n == nom or n.startswith(nom + " "))  # « Ralingen » = « Ralingen an der Sauer »
    for choix in ([x for x in _LIGNES if x[0] == cp and correspond(x[1])], [x for x in _LIGNES if x[0] == cp],
                  [x for x in _LIGNES if correspond(x[1])]):
        if choix:
            return round(sum(x[2] for x in choix) / len(choix), 4), round(sum(x[3] for x in choix) / len(choix), 4)
    return None
