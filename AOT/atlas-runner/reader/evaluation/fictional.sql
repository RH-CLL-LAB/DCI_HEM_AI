-- Fictional club practice data, SQLite. No files or extensions required.
CREATE TABLE attendance (member TEXT);
INSERT INTO attendance VALUES
('K'), ('K'), ('k'), ('001'), ('1'), ('1'), (NULL), (''), ('   '),
('9007199254740993'), ('9007199254740992'), (' K');

CREATE TABLE contact (code TEXT, member TEXT);
INSERT INTO contact VALUES ('A','q'), ('A','q'), ('B','r'), ('B','s'),
                           ('C',NULL), ('D','d');
CREATE TABLE visit (event INTEGER PRIMARY KEY, code TEXT, alternate TEXT);
INSERT INTO visit VALUES (1,'A','q'), (2,'A',NULL), (3,'B','q'),
 (4,'C','d'), (5,'D','q'), (6,'X','q'), (7,NULL,'d'), (8,'','q');

CREATE TABLE practice (event INTEGER PRIMARY KEY, member TEXT, day INTEGER);
INSERT INTO practice VALUES (1,'a',-14), (2,'a',-2), (3,'a',-2),
 (4,'a',0), (5,'b',-15), (6,'b',-14), (7,'c',NULL), (8,'d',-1);

CREATE TABLE game (member TEXT, day INTEGER, end_day INTEGER);
INSERT INTO game VALUES ('a',0,90), ('a',12,90), ('a',12,90),
 ('a',80,90), ('b',91,100), ('c',90,90), ('d',20,10), ('e',NULL,90);

CREATE TABLE by_team (team TEXT, total INTEGER, present INTEGER);
INSERT INTO by_team VALUES ('a',16,4), ('b',16,5), ('c',16,11),
 ('d',16,12), ('e',16,16), ('f',16,0);

CREATE TABLE permission (route TEXT, measured INTEGER, authorised INTEGER,
                        same_store INTEGER, window_reviewed INTEGER);
INSERT INTO permission VALUES ('a',1,0,1,1), ('b',1,1,0,1), ('c',1,1,1,1),
 ('d',1,1,1,0), ('e',0,1,1,1), ('f',1,NULL,1,1);
