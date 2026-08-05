add_library('minim')
import os, random

PATH = os.getcwd()
player = Minim(this)


# ==========================================================================
# Networking: talks to the Flask/MongoDB backend in ../server over HTTP, and
# to its TCP match relay for real-time PvP state sync. This used to live in
# its own network.pyde tab, but Processing's Python Mode does not guarantee
# tabs load in a particular order, and Naruto_Fan_Club.pyde's own top-level
# code needs `api` to exist immediately -- so it's defined here, first, in
# the main tab instead.
#
# Edit SERVER_HOST/SERVER_PORT below to point at wherever `python server/run.py`
# is running: 127.0.0.1 to test on this machine, a LAN IP if playing with a
# friend on the same network, or a public host if the server is deployed
# somewhere reachable by both of you.
# ==========================================================================

import json
import socket
import sys
import threading
try:
    import Queue as queue_module
except ImportError:
    import queue as queue_module

from java.net import URL
from java.io import BufferedReader, InputStreamReader, OutputStreamWriter

SERVER_HOST = "127.0.0.1"
SERVER_PORT = 5050
RELAY_HOST = SERVER_HOST
DEFAULT_RELAY_PORT = 6001


def _api_url(path):
    return "http://{0}:{1}{2}".format(SERVER_HOST, SERVER_PORT, path)


def _http_request(method, path, body, token):
    url = URL(_api_url(path))
    conn = url.openConnection()
    conn.setRequestMethod(method)
    conn.setConnectTimeout(15000)
    conn.setReadTimeout(15000)
    conn.setRequestProperty("Content-Type", "application/json")
    if token:
        conn.setRequestProperty("Authorization", "Bearer " + token)
    if body is not None:
        conn.setDoOutput(True)
        writer = OutputStreamWriter(conn.getOutputStream(), "UTF-8")
        writer.write(json.dumps(body))
        writer.flush()
        writer.close()

    status = conn.getResponseCode()
    stream = conn.getInputStream() if status < 400 else conn.getErrorStream()
    text = ""
    if stream is not None:
        reader = BufferedReader(InputStreamReader(stream, "UTF-8"))
        line = reader.readLine()
        while line is not None:
            text += line
            line = reader.readLine()
        reader.close()

    data = {}
    if text:
        try:
            data = json.loads(text)
        except ValueError:
            data = {}
    return status, data


class ApiError(Exception):
    def __init__(self, status, data):
        self.status = status
        self.data = data
        message = "request failed"
        if isinstance(data, dict) and data.get("error"):
            message = data["error"]
        Exception.__init__(self, "{0} ({1})".format(message, status))


class Api:
    """Thin client for the Flask backend. Raises ApiError on any failure."""

    def __init__(self):
        self.token = None
        self.username = None

    def _request(self, method, path, body=None, auth=False):
        token = self.token if auth else None
        try:
            status, data = _http_request(method, path, body, token)
        except ApiError:
            raise
        except:
            # Bare except on purpose: java.net.* exceptions raised by the
            # HttpURLConnection calls in _http_request (timeouts, connection
            # refused, unknown host, ...) do not reliably get caught by
            # "except Exception" in Jython since they cross the Java/Python
            # boundary via reflection -- a bare except is the only thing
            # that reliably catches them, so a slow/unreachable server shows
            # a message on screen instead of crashing the whole sketch.
            exc = sys.exc_info()[1]
            raise ApiError(0, {"error": "could not reach server: {0}".format(exc)})
        if status >= 400:
            raise ApiError(status, data)
        return data

    def signup(self, username, password):
        data = self._request("POST", "/signup", {"username": username, "password": password})
        self.token = data["token"]
        self.username = data["username"]
        return data

    def login(self, username, password):
        data = self._request("POST", "/login", {"username": username, "password": password})
        self.token = data["token"]
        self.username = data["username"]
        return data

    def logout(self):
        self.token = None
        self.username = None

    def heartbeat(self):
        return self._request("POST", "/heartbeat", {}, auth=True)

    def send_friend_request(self, username):
        return self._request("POST", "/friends/request", {"username": username}, auth=True)

    def accept_friend(self, username):
        return self._request("POST", "/friends/accept", {"username": username}, auth=True)

    def list_friends(self):
        return self._request("GET", "/friends", auth=True).get("friends", [])

    def list_requests(self):
        return self._request("GET", "/friends/requests", auth=True).get("requests", [])

    def create_challenge(self, opponent):
        return self._request("POST", "/challenges", {"opponent": opponent}, auth=True)

    def poll_pending_challenges(self):
        return self._request("GET", "/challenges/pending", auth=True).get("challenges", [])

    def challenge_status(self, match_id):
        return self._request("GET", "/challenges/{0}".format(match_id), auth=True)

    def accept_challenge(self, match_id):
        return self._request("POST", "/challenges/{0}/accept".format(match_id), {}, auth=True)

    def decline_challenge(self, match_id):
        return self._request("POST", "/challenges/{0}/decline".format(match_id), {}, auth=True)

    def finish_challenge(self, match_id, winner):
        return self._request("POST", "/challenges/{0}/finish".format(match_id), {"winner": winner}, auth=True)

    def get_leaderboard(self):
        return self._request("GET", "/leaderboard").get("leaderboard", [])

    def post_score(self, score):
        return self._request("POST", "/leaderboard", {"score": score}, auth=True)


class MatchConnection:
    """TCP connection to the relay server for one PvP match.

    Connects and JOINs immediately. `ready` flips to True once the opponent
    has also joined. Call `poll()` every frame to drain incoming opponent
    state without blocking the render loop.
    """

    def __init__(self, match_id, username, relay_port=None):
        self.match_id = match_id
        self.username = username
        self.host = RELAY_HOST
        self.port = relay_port or DEFAULT_RELAY_PORT
        self.incoming = queue_module.Queue()
        self.sock = None
        self.connected = False
        self.ready = False
        self.error = None
        self._connect()

    def _connect(self):
        try:
            self.sock = socket.create_connection((self.host, self.port), 5)
            self.sock.sendall("JOIN {0} {1}\n".format(self.match_id, self.username))
            self.connected = True
            reader_thread = threading.Thread(target=self._read_loop)
            reader_thread.daemon = True
            reader_thread.start()
        except Exception as exc:
            self.error = str(exc)
            self.connected = False

    def _read_loop(self):
        buf = ""
        try:
            while True:
                chunk = self.sock.recv(4096)
                if not chunk:
                    break
                buf += chunk
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    if line == "READY":
                        self.ready = True
                    else:
                        try:
                            self.incoming.put(json.loads(line))
                        except ValueError:
                            pass
        except Exception as exc:
            self.error = str(exc)
        finally:
            self.connected = False

    def send_state(self, state):
        if not self.connected or self.sock is None:
            return
        try:
            self.sock.sendall(json.dumps(state) + "\n")
        except Exception as exc:
            self.error = str(exc)
            self.connected = False

    def poll(self):
        messages = []
        while True:
            try:
                messages.append(self.incoming.get_nowait())
            except queue_module.Empty:
                break
        return messages

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except Exception:
                pass
        self.connected = False


# Single shared Api client for the whole sketch.
api = Api()


class Creature:
    def __init__ (self, x,y,g,w,h,F):
        self.x = x
        self.y = y
        self.mid_x = w//2
        self.mid_y = h//2
        self.vx = 0
        self.vy = 0
        self.g = g
        self.w=w
        self.h=h
        self.slice_row = 0
        self.slice = 0
        self.sprite_increment = 0.1
        self.F=F
        self.dir = 1
        self.health = 100


    # drops objects
    def gravity(self):
        for p in game.platforms:
            if self.x+self.mid_x  >=  p.x and self.x+self.mid_x <= p.x +p.w and self.y+self.h <= p.y:
                self.g = p.y
                break
            else:
                self.g = game.g


        if self.y+self.h < self.g:
            self.vy += 0.3

            if self.y+self.h+self.vy > self.g:
                self.vy = self.g - (self.y+self.h)
        else:
            self.vy = 0

    def update(self):
        self.gravity()

        self.x += self.vx
        self.y += self.vy

    def display(self):
        self.update()

        # if attack sprite has been cycled through, change to stance
        if True in game.character.attacks.values() and game.character.slice+game.character.sprite_increment >= self.F:
            if game.character.attacks[' '] == True:
                pass
            else:
                game.character.change_to_stance()

        # update which slice of sprite to display
        self.slice = (self.slice+self.sprite_increment)%self.F

        # if character is moving, change direction
        if self.vx != 0:
            self.dir = self.vx

        # displaying health bar
        fill(0)
        rect(self.x-game.x,self.y-10,80,5)
        fill(255,0,0)
        rect(self.x-game.x, self.y-10,(self.health/100)*80,5)

        # displaying sprite based on direction the character is facing
        if self.dir > 0:
            image(self.img,self.x-game.x,self.y,self.w,self.h,int(self.slice)*self.w,self.slice_row,(int(self.slice)+1)*self.w,self.h+self.slice_row)
        elif self.dir <0:
            image(self.img,self.x-game.x,self.y,self.w,self.h,(int(self.slice)+1)*self.w,self.slice_row,int(self.slice)*self.w,self.h+self.slice_row)


class Enemy(Creature):
    def __init__(self, x,y,g,w,h,F,character_name, x1, x2):
        Creature.__init__(self, x,y,g,w,h,F)
        self.character_name = character_name                                # holds name of character
        self.img = loadImage(PATH+"/images/{0}.png".format(character_name)) # sprite loading
        self.image_name = "{0} stance".format(character_name)               # loading with stance on initialization
        self.slice_row = 0                                                  # holds pixel location of set of sprites from spritesheet
        self.attack_check = False                                           # checks if enemy is attacking
        self.attack_hit = False                                             # checks if enemy has been hit
        self.x1 = x1                                                        # left boundary for enemy
        self.x2 = x2                                                        # right boundary for enemy
        self.state = 'ALIVE'                                                # checks if enemy is dead or alive
        self.start = True                                                   # checks if enemy has already taken damage

    # changing to damage sprites
    def change_to_damage(self):
        if self.start:
            self.slice = 0
        if self.health > 0:
            self.F = 1
            if self.character_name == 'itachi':
                self.slice_row = 320
                self.w = 80
            elif self.character_name == 'sasori':
                self.slice_row = 400
                self.w = 80
            elif self.character_name == 'kisame':
                self.slice_row = 420
                if self.start: self.y += 20
                self.w = 100
                self.h = 80
        else:
            if self.character_name == 'itachi':
                self.F = 6
                self.slice_row = 320
                self.w = 80
            elif self.character_name == 'sasori':
                self.F = 10
                self.slice_row = 400
                self.w = 80
            elif self.character_name == 'kisame':
                if self.start: self.y += 20
                self.F = 10
                self.w = 100
                self.h = 80
                self.slice_row = 420
            self.state = 'DEAD'

        self.start = False
        self.attack_check = False


    # changing to running sprites
    def change_to_run(self):
        if self.attack_check:
            if self.character_name == 'kisame':
                self.y += 20
            self.w = 80
            self.h = 80
            self.attack_check = False
        self.F=6
        self.image_name = "{0} run".format(self.character_name)
        if self.character_name == 'itachi':
            self.slice_row = 80
        elif self.character_name == 'kisame'or self.character_name == 'sasori':
            self.slice_row = 160


    # changing to stance sprites
    def change_to_stance(self):
        if self.character_name == 'kisame':
            self.h = 80
            self.w = 80
        self.F = 4
        self.image_name = "{0} stance".format(self.character_name)
        self.slice_row = 0

        self.start = False


    # changing to attack sprites
    def change_to_attack(self):
        if self.character_name == 'itachi':
            self.F = 13
            self.slice_row = 240
        elif self.character_name == 'kisame':
            if not self.attack_check:
                self.y -= 20
            self.w = 140
            self.h = 100
            self.slice_row = 320
            self.F = 16
        elif self.character_name == 'sasori':
            self.F = 23
            self.w = 120
            self.slice_row = 320
        if not self.attack_check:
            self.slice = 0
        self.image_name = "{0}'s attack".format(self.character_name)


        self.attack_check = True
        self.start = True

        # reducing game character health when in range
        if -50 <= self.x - game.character.x <= 30 and game.character.y <= self.y + self.h <= game.character.y + game.character.h:
                self.attack_hit = True
                if game.character.health - 0.2 < 0:
                    game.character.health = 0
                else:
                    game.character.health -= 0.2




    # controls behaviour of enemy
    def update(self):
        self.gravity()

        # checking if enemy has been killed
        if self.health <= 0:
            if int(self.slice+self.sprite_increment) < self.F-1:
                self.change_to_damage()
            else:
                game.character.attack_hit = False
                game.enemies.remove(self)
                game.score += 1
                if game.score % 7 == 0:
                    game.character.health_refill_flag = True

        # checking if game character is within range of enemy
        elif self.x-self.x1 <= game.character.x+game.character.mid_x <= self.x + self.x2:
            if -50 <= self.x - game.character.x <= 30 and game.character.y <= self.y + self.h <= game.character.y + game.character.h:
                self.vx = 0
                if game.character.attack_hit and self.health > 0:
                    self.change_to_damage()
                    game.character.attack_hit = False
                else:
                    self.change_to_attack()
            elif self.x - game.character.x < -50:
                self.change_to_run()
                self.vx = 3
                if self.vx + self.x > game.character.x + 30:
                    self.vx = (game.character.x+ 30) - self.x
            elif self.x - game.character.x > 30:
                self.change_to_run()
                self.vx = -3
                if self.vx + self.x < game.character.x - 30:
                    self.vx = (game.character.x - 30) - self.x

        # changing to stance if game character is not in range
        else:
            self.change_to_stance()
            self.vx = 0

        if self in game.enemies:
            self.x += self.vx
            self.y += self.vy
        else:
            del self    # removing enemy from game

class Player(Creature):
    def __init__(self, x,y,g,w,h,F,character_name):
        Creature.__init__(self, x,y,g,w,h,F)
        self.character_name = character_name                                            # holds name of character
        self.keyHandlers = {LEFT:False, RIGHT:False, UP:False, DOWN:False, SHIFT:False} # controls for character
        self.attacks = {'d':False, 'f':False, 's':False, ' ':False}                     # checks character's moves
        self.img = loadImage(PATH+"/images/{0}.png".format(character_name))             # sprite loading for character
        self.image_name = "{0} stance".format(character_name)                           # changing to stance on instantiation
        self.slice_row = 0                                                              # holds pixel location of set of sprites from sheet
        self.attack_check = False                                                       # checks if character is attacking
        self.attack_hit = False                                                         # checks if character hits enemy
        self.special_attack = False                                                     # checks if character is performing special attack
        self.start = True                                                               # checks if character has been hit
        self.character_select = player.loadFile(PATH+"/sounds/{}.wav".format(character_name))
        self.character_select.play()
        self.special_attack_sfx = player.loadFile(PATH+"/sounds/special attack.wav")
        self.special_attack_sfx_flag = True                                             # checks if sound effect for special attack is playing
        self.health_refill_flag = False                                                 # checks if health has to be refilled


    # changes to walk sprites
    def change_to_walk(self):
        if self.character_name == 'sakura':
            self.F = 5
        else:
            self.F=6
        self.image_name = "{0} walk".format(self.character_name)
        if self.character_name == 'sakura' or self.character_name == 'kakashi':
            self.w = 60
            self.slice_row = 80
        else:
            self.slice_row = 60

        if game.walking_sound.position() == game.walking_sound.length():
            game.walking_sound.rewind()
            game.walking_sound.play()
        else:
            game.walking_sound.play()

    # changes to crouch sprites
    def change_to_crouch(self):
        self.F=1
        self.image_name = "{0} crouch".format(self.character_name)
        if self.character_name == 'sakura' or self.character_name == 'kakashi':
            self.slice_row = 240
        else:
            self.slice_row = 180

    # changes to crouch walk sprites
    def change_to_crouch_walk(self):
        self.F=6
        self.image_name = "{0} crouch walk".format(self.character_name)
        if self.character_name == 'sakura' or self.character_name == 'kakashi':
            self.slice_row = 320
        else:
            self.slice_row = 240

    # changes to jump sprites
    def change_to_jump(self):
        self.F=1
        self.image_name = "{0} jump".format(self.character_name)
        if self.character_name == 'sakura' or self.character_name == 'kakashi':
            self.slice_row = 400
        else:
            self.slice_row = 300

    # changes to run sprites
    def change_to_run(self):
        self.F=6
        self.image_name = "{0} run".format(self.character_name)
        if self.character_name == 'sakura' or self.character_name == 'kakashi':
            self.slice_row = 160
            self.w = 60
        else:
            self.slice_row = 120

        if game.running_sound.position() == game.running_sound.length():
            game.running_sound.rewind()
            game.running_sound.play()
        else:
            game.running_sound.play()

    # changes to stance sprites
    def change_to_stance(self):
        game.running_sound.pause()
        game.walking_sound.pause()
        game.attack_sound.pause()
        if self.character_name == 'sakura':
            self.F = 5
            self.w = 60
            self.h = 80
        else:
            if self.character_name == 'kakashi':
                self.w = 60
                self.h = 80
            elif self.character_name == 'naruto':
                self.w = 60
                self.h = 60
            self.F=6
        self.image_name = "{0} stance".format(self.character_name)
        self.slice_row = 0
        self.sprite_increment = 0.1

    # changes to attack sprites
    def change_to_attack(self,attack):
        self.attack = attack
        self.F = 4
        self.image_name = "{0}'s {1} attack".format(self.character_name, self.attack)
        if not self.attack_check:
            self.slice = 0
        if self.attack == "first":
            self.sprite_increment = 0.2
            if self.character_name == 'sakura' or self.character_name == 'kakashi':
                self.slice_row = 480
                self.w = 60
            else:
                self.slice_row = 360
            game.attack_sound.rewind()
            game.attack_sound.play()
        elif self.attack == "second":
            self.sprite_increment = 0.2
            if self.character_name == 'sakura' or self.character_name == 'kakashi':
                self.w = 60
                self.slice_row = 560
            else:
                self.slice_row = 420
            game.attack_sound.rewind()
            game.attack_sound.play()
        elif self.attack == "third":
            self.sprite_increment = 0.2
            if self.character_name == 'sakura' or self.character_name == 'kakashi':
                self.slice_row = 640
                self.w = 60
            else:
                self.slice_row = 480
            game.attack_sound.rewind()
            game.attack_sound.play()
        elif self.attack == "special" and self.special_attack:
            self.sprite_increment = 0.2
            if self.character_name == 'kakashi':
                self.w = 80
                self.slice_row = 720
                self.F = 33
                if int(self.slice) >= self.F - 1:
                    self.special_attack = False
                    game.chidori.pause()
                    game.chidori.rewind()
                else:
                    game.chidori.play()
                if int(self.slice + self.sprite_increment) >= 21:
                    if self.dir > 0:
                        self.vx = 80
                    elif self.dir < 0:
                        self.vx = -80
                    self.update_position()

            elif self.character_name == 'sakura':
                if not self.attack_check:
                    self.y -= 40
                self.w = 100
                self.h = 120
                self.slice_row = 720
                self.F = 20
                if int(self.slice) >= self.F - 1:
                    self.special_attack = False
            elif self.character_name == 'naruto':
                if not self.attack_check:
                    self.y -= 80
                self.w = 200
                self.h = 140
                self.slice_row = 540
                self.F = 36
                if int(self.slice) >= self.F - 1:
                    self.special_attack = False
                    game.rasengan.pause()
                    game.rasengan.rewind()
                else:
                    game.rasengan.play()
                if 19 <= int(self.slice + self.sprite_increment) <= 25:
                    if self.dir > 0:
                        self.vx = 80
                    elif self.dir < 0:
                        self.vx = -80
                    self.update_position()
            self.special_attack_sfx_flag = True
        else:
            self.change_to_stance()

        self.attack_check = True
        self.start = True

        # checking if any enemy is being hit
        for enemy in game.enemies:
            if -50 <= enemy.x - self.x <= 30 and self.y <= enemy.y + enemy.h <= self.y + self.h:
                if enemy.attack_hit == True: enemy.attack_hit = False
                self.attack_hit = True
                if self.attack == 'special' and self.special_attack:
                    enemy.health = 0
                elif self.attack == 'special' and  not self.special_attack:
                    pass
                else:
                    if enemy.health - 10.5  < 0:
                        enemy.health = 0
                    else:
                        enemy.health -= 10.5



    # changing to damage sprites
    def change_to_damage(self):
        if self.start:
            self.slice = 0
        if self.health > 0:
            self.F = 1
            if self.character_name == 'naruto':
                self.slice_row = 680
                self.w = 60
                self.h = 60
            elif self.character_name == 'kakashi':
                self.slice_row = 800
                self.w = 80
                self.h = 80
            elif self.character_name == 'sakura':
                self.slice_row = 840
                self.w = 80
                self.h = 80
        else:
            if self.character_name == 'naruto':
                self.F = 6
                self.slice_row = 680
                self.w = 60
                self.h = 60
            elif self.character_name == 'kakashi':
                self.F = 6
                self.slice_row = 800
                self.w = 80
            elif self.character_name == 'sakura':
                self.F = 6
                self.w = 80
                self.h = 80
                self.slice_row = 840
            self.state = 'DEAD'

        self.start = False
        self.attack_check = False



    # changing the position of character
    def update_position(self):
        if self.x + self.vx < 0:
            pass
        else:
            self.x += self.vx
            if self.x >= game.w//2:
                game.x += self.vx
            else:
                game.x = 0

    # controls behaviour of character
    def update(self):
        self.gravity()

        # changing for directional keys pressed and updating vx accordingly
        if not self.vy < 0:
            if self.keyHandlers[SHIFT] and self.keyHandlers[LEFT]:
                self.vx = -5
            elif self.keyHandlers[SHIFT] and self.keyHandlers[RIGHT]:
                self.vx = 5
            elif self.keyHandlers[LEFT]:
                self.vx = -3
            elif self.keyHandlers[RIGHT]:
                self.vx = 3
            elif self.keyHandlers[DOWN] and self.keyHandlers[LEFT]:
                self.vx = -1
            elif self.keyHandlers[DOWN] and self.keyHandlers[RIGHT]:
                self.vx = 1
            else:
                self.vx = 0

        # checks for jump condition and updates vy
        if self.keyHandlers[UP] and self.vy == 0:
            self.vy = -10

        # maintains jump sprite till character reaches ground
        if self.vy < 0:
            self.change_to_jump()

        # changes to sprite stance when character gets to ground
        elif self.vy == 0 and self.image_name == "{0} jump".format(self.character_name):
            self.change_to_stance()
            if (self.keyHandlers[RIGHT] or self.keyHandlers[LEFT]) and self.keyHandlers[SHIFT]:
                self.change_to_run()
            elif self.keyHandlers[RIGHT] or self.keyHandlers[LEFT]:
                self.change_to_walk()



        # updating the position only if character is not crouching or jumping
        stationary = ["{0} stance".format(self.character_name), self.image_name != "{0} crouch".format(self.character_name)]
        if self.image_name not in stationary and (self.keyHandlers[RIGHT] or self.keyHandlers[LEFT]):
            self.update_position()
        self.y += self.vy

        # checking if player has taken damage
        if self.health <= 0:
            if int(self.slice+self.sprite_increment) < self.F-1:
                self.change_to_damage()
            else:
                game.state = "game over"

        # checking if character is being hit
        for e in game.enemies:
            if -50 <= e.x - self.x <= 30 and self.y <= e.y + e.h <= self.y + self.h:
                self.vx = 0
                if e.attack_hit == True and self.health > 0:
                    if random.randint(1,20) == 1:
                        self.change_to_damage()
                        e.attack_hit = False
                elif not self.attack_check:
                    self.change_to_stance()


class RemotePlayer(Creature):
    """Mirrors a friend's Player over the network during PvP. It never runs its
    own physics/input -- apply_state() just copies whatever the opponent's
    machine last broadcast, and display() draws that snapshot using the same
    sprite-slicing math Creature already uses."""

    def __init__(self, x, y, g, w, h, F, character_name):
        Creature.__init__(self, x, y, g, w, h, F)
        self.character_name = character_name
        self.img = loadImage(PATH+"/images/{0}.png".format(character_name))
        self.image_name = "{0} stance".format(character_name)

    def apply_state(self, state):
        self.x = state.get("x", self.x)
        self.y = state.get("y", self.y)
        self.dir = state.get("dir", self.dir)
        self.health = state.get("health", self.health)
        self.w = state.get("w", self.w)
        self.h = state.get("h", self.h)
        self.F = state.get("F", self.F)
        self.slice = state.get("slice", self.slice)
        self.slice_row = state.get("slice_row", self.slice_row)
        self.image_name = state.get("image_name", self.image_name)

    def update(self):
        pass

    def display(self):
        fill(0)
        rect(self.x-game.x, self.y-10, 80, 5)
        fill(255,0,0)
        rect(self.x-game.x, self.y-10, (self.health/100.0)*80, 5)

        if self.dir > 0:
            image(self.img,self.x-game.x,self.y,self.w,self.h,int(self.slice)*self.w,self.slice_row,(int(self.slice)+1)*self.w,self.h+self.slice_row)
        elif self.dir < 0:
            image(self.img,self.x-game.x,self.y,self.w,self.h,(int(self.slice)+1)*self.w,self.slice_row,int(self.slice)*self.w,self.h+self.slice_row)


class Platform:
    def __init__(self, x, y, w, h):
        self.x = x                                        # holds x coordinate of platform
        self.y = y                                        # holds y coordinate of platform
        self.w = w                                        # holds width of platform
        self.h = h                                        # holds height of platform
        self.img = loadImage(PATH+"/images/platform.png") # loading of platform sprite

    # printing of platform images on screen
    def display(self):
        image(self.img, self.x-game.x, self.y)

class Game:
    def __init__(self,w,h,g):
        self.pause = False
        self.state = "menu"
        self.x=0
        self.w=w
        self.h=h
        self.g=g
        self.plat_cnt = 0
        self.score = 0
        self.current_player = ''
        self.score_posted = False
        self.leaderboard_loaded = False
        self.leaderboard_data = []

        # --- account / friends / PvP state ---
        self.pending_destination = "menu"
        self.username_input = []
        self.password_input = []
        self.active_field = "username"
        self.auth_error = ""
        self.add_friend_input = []
        self.friends = []
        self.friend_requests = []
        self.incoming_challenges = []
        self.friends_loaded = False
        self.last_friends_poll = 0
        self.last_challenge_poll = 0
        self.last_heartbeat = 0
        self.status_message = ""
        self.click_targets = []
        self.outgoing_match_id = None
        self.match_connection = None
        self.opponent = None
        self.pvp_role = None
        self.pvp_opponent_username = None
        self.pvp_winner = None
        self.local_selected = False
        self.opponent_selected = False
        self.match_finished_reported = False

        # loading of game sounds
        self.game_over_sound = player.loadFile(PATH+"/sounds/gameover.wav")
        self.health_replenish = player.loadFile(PATH+"/sounds/health replenish.wav")
        self.menu_music = player.loadFile(PATH+"/sounds/Blue Bird.mp3")
        self.play_background_effect = player.loadFile(PATH+"/sounds/forest.mp3")
        self.selection_sound = player.loadFile(PATH+"/sounds/selection.wav")
        self.walking_sound = player.loadFile(PATH+"/sounds/walking.mp3")
        self.running_sound = player.loadFile(PATH+"/sounds/running.mp3")
        self.attack_sound = player.loadFile(PATH+"/sounds/fist-punch-kick.mp3")
        self.rasengan = player.loadFile(PATH+"/sounds/rasengan.mp3")
        self.chidori = player.loadFile(PATH+"/sounds/chidori.mp3")

        self.menu_music.loop()

        # loading of game images
        self.menu_img = loadImage(PATH+"/images/menu.png")
        self.leaderboard_img = loadImage(PATH+"/images/leaderboard.jpg")
        self.mugshots = loadImage(PATH+"/images/mugshots copy.jpg")
        self.player_name_screen_img = loadImage(PATH+"/images/player name screen.jpg")
        self.pause_img = loadImage(PATH+"/images/pause.png")
        self.instructions_page_img = loadImage(PATH+"/images/instructions_page.png")

        self.bg_imgs = []
        for i in range(1,6):
            self.bg_imgs.append(loadImage(PATH+"/background/{0}.png".format(i)))

        # initializing enemies + platforms (also used to reset the solo arena
        # after a PvP match has emptied them out)
        self.enemies = []
        self.platforms = []
        self._setup_solo_arena()

    # (re)builds the solo side-scroller's enemies and platforms. Called on
    # startup, on solo replay, and whenever the menu sends the player into
    # solo play -- PvP clears both lists out, so this guards against stale
    # empty lists leaking into the next solo game.
    def _setup_solo_arena(self):
        del self.platforms[:]
        for i in range(3):
            self.platforms.append(Platform(480+i*300, 500-i*150, 200, 50))

        del self.enemies[:]
        enemies = ['kisame','itachi','sasori']
        for i in range(5):
            self.enemies.append(Enemy(600+i*300, 100, self.g, 80, 80, 4, random.choice(enemies),200,200))

    # --- small UI helpers shared by the new account/friends/PvP screens ---
    def _text_hit(self, label, x, y, size):
        textSize(size)
        w = textWidth(label)
        return x <= mouseX <= x + w and y - size <= mouseY <= y + 6

    def _draw_clickable(self, label, x, y, size=30, action=None, payload=None):
        hovering = self._text_hit(label, x, y, size)
        textSize(size)
        textAlign(LEFT)
        if hovering:
            fill(0, 255, 0)
        else:
            fill(255)
        text(label, x, y)
        if action is not None:
            self.click_targets.append((action, payload, label, x, y, size))
        return hovering


    # sets up for a new game
    def reset(self):
        self.x = 0
        self.score = 0
        self.score_posted = False
        self._setup_solo_arena()

        del self.character

        self.state = "menu"

    # displays screen for game over condition
    def game_over(self):
        image(self.menu_img,0,0)
        fill(255)
        textAlign(BASELINE)
        text("GAME OVER!!!", 140, 200)
        text("No. of kills: {}".format(self.score), 140, 300)
        text("Menu",140,400)
        if 140 <= mouseX <= 270 and 365 <= mouseY <= 400:
            fill(0,255,0)
            text("Menu", 140, 400)
        if self.game_over_sound.position() == self.game_over_sound.length():
            pass
        else:
            self.game_over_sound.play()

        if not self.score_posted:
            self.score_posted = True
            try:
                api.post_score(self.score)
            except Exception:
                pass

    # displays instructions page
    def instructions_page(self):
        image(self.instructions_page_img,0,0)
        fill(255)
        textAlign(CENTER)
        textSize(50)
        text("Instructions", 640, 40)
        textAlign(BASELINE)
        textSize(30)
        text("1. Use the arrow keys to move the character.", 20, 100)
        text("2. Hold Shift while moving to make the character run.", 20, 170)
        text("3. Press the down arrow key to make the character crouch.", 20, 240)
        text("4. Crouch walk by pressing down arrow with left/right arrow.", 20, 310)
        text("5. Press the up arrow key to make the character jump.", 20, 380)
        text("6. Press 's', 'd', or 'f' to attack.", 20, 450)
        text("7. After 3 kills, press the space bar to perform a special attack.", 20, 520)
        text("8. Health replenishes after 7 kills.", 20, 590)
        textSize(50)
        text("Click to go to MENU", 100,690)
        if 100 <= mouseX <= 585 and 655 <= mouseY <= 695:
            fill(0,255,0)
            text("Click to go to MENU", 100, 690)

    # displays screen for menu
    def menu(self):
        self.game_over_sound.rewind()
        self.walking_sound.pause()
        self.running_sound.pause()
        self.attack_sound.pause()
        self.rasengan.pause()
        self.chidori.pause()
        image(self.menu_img,0,0)
        fill(255)

        if api.token:
            textAlign(LEFT)
            textSize(20)
            fill(200)
            text("Logged in as {0}".format(api.username), 20, 30)

        items = [
            ("Play Solo", "play_solo"),
            ("Play vs Friend", "play_vs_friend"),
            ("Leaderboard", "leaderboard"),
            ("Instructions", "instructions"),
            ("Exit", "exit"),
        ]
        y = 250
        for label, action in items:
            self._draw_clickable(label, 100, y, 45, action=action)
            y += 100

    # --- login / signup ---
    def auth_screen(self, mode):
        image(self.player_name_screen_img, 0, 0)
        fill(255)
        textAlign(CENTER)
        textSize(50)
        text("Log In" if mode == "login" else "Create Account", self.w//2, 110)

        textAlign(LEFT)
        textSize(28)
        fill(255)
        text("Username:", 300, 260)
        text("Password:", 300, 340)

        if self.active_field == "username":
            stroke(0, 255, 0)
        else:
            stroke(180)
        strokeWeight(2)
        noFill()
        rect(300, 275, 400, 40)

        if self.active_field == "password":
            stroke(0, 255, 0)
        else:
            stroke(180)
        rect(300, 355, 400, 40)
        noStroke()

        fill(255)
        text("".join(self.username_input), 312, 302)
        text("*" * len(self.password_input), 312, 382)

        textSize(18)
        fill(200)
        text("Click a box to select it, type, press Enter to submit", 300, 430)

        if self.auth_error:
            fill(255, 100, 100)
            textSize(20)
            text(self.auth_error, 300, 460)

        switch_label = "New here? Create an account" if mode == "login" else "Already have an account? Log in"
        self._draw_clickable(switch_label, 300, 520, 24, action="switch_auth")
        self._draw_clickable("Submit", 300, 580, 30, action="submit_auth")
        self._draw_clickable("Back to Menu", 300, 640, 30, action="back_to_menu")

    # --- friends / PvP matchmaking ---
    def friends_screen(self):
        if not self.friends_loaded or millis() - self.last_friends_poll > 3000:
            _refresh_friends()

        fill(20, 20, 30)
        rect(0, 0, self.w, self.h)
        fill(255)
        textAlign(CENTER)
        textSize(50)
        text("Friends", self.w//2, 60)

        textAlign(LEFT)
        textSize(22)
        fill(200)
        text("Add a friend by username:", 60, 120)
        stroke(0, 255, 0)
        strokeWeight(2)
        noFill()
        rect(60, 135, 300, 35)
        noStroke()
        fill(255)
        text("".join(self.add_friend_input), 70, 160)
        self._draw_clickable("Send Request", 380, 162, 22, action="send_request")

        if self.status_message:
            fill(255, 220, 120)
            textSize(18)
            text(self.status_message, 60, 195)

        y = 240
        fill(255)
        textSize(24)
        text("Incoming friend requests:", 60, y)
        y += 35
        if not self.friend_requests:
            fill(150)
            textSize(18)
            text("(none)", 80, y)
            y += 30
        else:
            for requester in self.friend_requests:
                fill(255)
                textSize(18)
                text(requester, 80, y)
                self._draw_clickable("Accept", 300, y, 18, action="accept_request", payload=requester)
                y += 30

        y += 20
        fill(255)
        textSize(24)
        text("Incoming challenges:", 60, y)
        y += 35
        if not self.incoming_challenges:
            fill(150)
            textSize(18)
            text("(none)", 80, y)
            y += 30
        else:
            for ch in self.incoming_challenges:
                fill(255)
                textSize(18)
                text("{0} challenged you!".format(ch["challenger"]), 80, y)
                self._draw_clickable("Accept", 350, y, 18, action="accept_challenge", payload=ch["match_id"])
                self._draw_clickable("Decline", 430, y, 18, action="decline_challenge", payload=ch["match_id"])
                y += 30

        y += 20
        fill(255)
        textSize(24)
        text("Your friends:", 60, y)
        y += 35
        if not self.friends:
            fill(150)
            textSize(18)
            text("(add a friend above to get started)", 80, y)
            y += 30
        else:
            for friend in self.friends:
                if friend["online"]:
                    fill(120, 255, 120)
                    status = "online"
                else:
                    fill(150)
                    status = "offline"
                textSize(18)
                text("{0} ({1})".format(friend["username"], status), 80, y)
                if friend["online"]:
                    self._draw_clickable("Challenge", 350, y, 18, action="challenge", payload=friend["username"])
                y += 30

        self._draw_clickable("Back to Menu", 60, self.h - 30, 26, action="back_to_menu")

    def challenge_wait_screen(self):
        fill(20, 20, 30)
        rect(0, 0, self.w, self.h)
        fill(255)
        textAlign(CENTER)
        textSize(40)
        text("Waiting for {0} to accept...".format(self.pvp_opponent_username), self.w//2, 300)
        self._draw_clickable("Cancel", self.w//2 - 40, 400, 26, action="cancel_challenge")

        if self.status_message:
            fill(255, 150, 150)
            textSize(20)
            textAlign(CENTER)
            text(self.status_message, self.w//2, 450)

        if millis() - self.last_challenge_poll > 1000:
            self.last_challenge_poll = millis()
            try:
                status_data = api.challenge_status(self.outgoing_match_id)
                if status_data["status"] == "active":
                    self._start_match(self.outgoing_match_id, status_data.get("relay_port"))
                elif status_data["status"] == "declined":
                    self.status_message = "{0} declined your challenge".format(self.pvp_opponent_username)
                    self.state = "friends"
            except Exception as exc:
                self.status_message = "Could not reach server: {0}".format(exc)

    def _start_match(self, match_id, relay_port):
        self.outgoing_match_id = match_id
        self.local_selected = False
        self.opponent_selected = False
        self.opponent = None
        self.pvp_winner = None
        self.match_finished_reported = False
        self.status_message = ""
        del self.platforms[:]
        del self.enemies[:]
        self.match_connection = MatchConnection(match_id, api.username, relay_port)
        self.state = "pvp_character_select"

    def pvp_character_select_screen(self):
        self.character_screen()
        fill(255)
        textAlign(CENTER)
        textSize(30)
        if not self.match_connection or not self.match_connection.connected:
            text("Connecting...", self.w//2, 690)
        elif not self.match_connection.ready:
            text("Waiting for opponent to connect...", self.w//2, 690)
        elif self.local_selected and not self.opponent_selected:
            text("Waiting for {0} to choose...".format(self.pvp_opponent_username), self.w//2, 690)
        elif not self.local_selected:
            text("Choose your character!", self.w//2, 690)

        if self.match_connection:
            for msg in self.match_connection.poll():
                if msg.get("type") == "select" and not self.opponent_selected:
                    self._spawn_opponent(msg.get("character"))
                    self.opponent_selected = True

        if self.local_selected and self.opponent_selected:
            self.state = "pvp_play"

    def pvp_select_character(self, character):
        if self.pvp_role == "challenger":
            x, dir_ = 300, 1
        else:
            x, dir_ = 700, -1
        if character == "naruto":
            self.character = Player(x,525,self.g,60,60,6,"naruto")
        elif character == "kakashi":
            self.character = Player(x,505,self.g,60,80,6,"kakashi")
        elif character == "sakura":
            self.character = Player(x,505,self.g,60,80,5,"sakura")
        self.character.dir = dir_
        strokeWeight(1)
        self.local_selected = True
        if self.match_connection:
            self.match_connection.send_state({"type": "select", "character": character})

    def _spawn_opponent(self, character_name):
        if self.pvp_role == "challenger":
            x, dir_ = 700, -1
        else:
            x, dir_ = 300, 1
        if character_name == "naruto":
            w, h, F, y = 60, 60, 6, 525
        elif character_name == "kakashi":
            w, h, F, y = 60, 80, 6, 505
        else:
            w, h, F, y = 60, 80, 5, 505
        self.opponent = RemotePlayer(x, y, self.g, w, h, F, character_name)
        self.opponent.dir = dir_

    def pvp_play(self):
        self.x = 0
        image(self.bg_imgs[0], 0, 0, self.w, self.h)

        for msg in self.match_connection.poll():
            msg_type = msg.get("type")
            if msg_type == "state":
                self.opponent.apply_state(msg)
            elif msg_type == "attack":
                ox = msg.get("x", self.opponent.x)
                oy = msg.get("y", self.opponent.y)
                oh = msg.get("h", self.opponent.h)
                if -50 <= ox - self.character.x <= 30 and self.character.y <= oy+oh <= self.character.y+self.character.h:
                    if msg.get("attack_type") == "special":
                        self.character.health = 0
                    elif self.character.health - 10.5 < 0:
                        self.character.health = 0
                    else:
                        self.character.health -= 10.5
                    self.character.change_to_damage()

        self.character.display()
        if self.opponent is not None:
            self.opponent.display()

        fill(255)
        textAlign(CENTER)
        textSize(18)
        text(api.username, self.character.x - self.x + self.character.mid_x, self.character.y - 20)
        if self.opponent is not None:
            text(self.pvp_opponent_username, self.opponent.x - self.x + self.opponent.mid_x, self.opponent.y - 20)

        if self.match_connection.connected:
            self.match_connection.send_state({
                "type": "state",
                "x": self.character.x, "y": self.character.y,
                "dir": self.character.dir, "health": self.character.health,
                "w": self.character.w, "h": self.character.h, "F": self.character.F,
                "slice": self.character.slice, "slice_row": self.character.slice_row,
                "image_name": self.character.image_name,
            })
        else:
            fill(255, 100, 100)
            textAlign(CENTER)
            textSize(24)
            text("Connection lost", self.w//2, 40)

        self._draw_clickable("Forfeit", 20, self.h - 20, 22, action="forfeit_match")

        if self.character.health <= 0:
            self.pvp_winner = self.pvp_opponent_username
            self.state = "pvp_over"
        elif self.opponent is not None and self.opponent.health <= 0:
            self.pvp_winner = api.username
            self.state = "pvp_over"

    def pvp_over_screen(self):
        if not self.match_finished_reported:
            self.match_finished_reported = True
            if self.pvp_role == "challenger" and self.outgoing_match_id:
                try:
                    api.finish_challenge(self.outgoing_match_id, self.pvp_winner)
                except Exception:
                    pass

        image(self.menu_img, 0, 0)
        fill(255)
        textAlign(CENTER)
        textSize(50)
        if self.pvp_winner == api.username:
            text("YOU WIN!", self.w//2, 200)
        else:
            text("{0} WINS".format(self.pvp_winner), self.w//2, 200)
        self._draw_clickable("Back to Menu", self.w//2 - 100, 400, 30, action="back_to_menu")

    def _end_match(self):
        if self.match_connection is not None:
            self.match_connection.close()
        self.match_connection = None
        self.opponent = None
        self.pvp_role = None
        self.pvp_opponent_username = None
        self.pvp_winner = None
        self.local_selected = False
        self.opponent_selected = False
        self.match_finished_reported = False
        self._setup_solo_arena()
        self.state = "menu"

    # instantiating  game character (solo)
    def character_select(self, character):
        if character == "naruto":
            self.character = Player(0,525,self.g,60,60,6,"naruto")
        elif character == "kakashi":
            self.character = Player(0,505,self.g,60,80,6,"kakashi")
        elif character == "sakura":
            self.character = Player(0,505,self.g,60,80,5,"sakura")
        strokeWeight(1)
        self.state = "play"

    # displaying screen for character selection (shared by solo and PvP)
    def character_screen(self):
        image(self.mugshots,0,0)
        fill(255)
        textAlign(BASELINE)
        text("Select character", 350, 50)
        if 0 <= mouseX <= 427:
            noFill()
            strokeWeight(5)
            stroke(0,255,0)
            rect(0,0,427,720)
        elif 427 < mouseX <= 855:
            noFill()
            strokeWeight(5)
            stroke(0,255,0)
            rect(427,0,428,720)
        elif 855 < mouseX <= 1280:
            noFill()
            strokeWeight(5)
            stroke(0,255,0)
            rect(855,0,425,720)

    # displays leaderboard
    def leaderboard_display(self):
        if not self.leaderboard_loaded:
            try:
                self.leaderboard_data = api.get_leaderboard()
            except Exception as exc:
                self.leaderboard_data = []
                self.status_message = "Could not load leaderboard: {0}".format(exc)
            self.leaderboard_loaded = True

        fill(255)
        image(self.leaderboard_img,0,0)
        textAlign(CENTER)
        text("LEADERBOARD",400,50)
        textAlign(BASELINE)
        text("NAME", 100,150)
        text("KILLS", 600, 150)
        cnt = 0
        for entry in self.leaderboard_data:
            text("{0}. {1}".format(cnt+1, entry["username"]), 50, 250+cnt*50)
            text("{0}".format(entry["high_score"]), 630, 250+cnt*50)
            cnt += 1
        text("Click to go to MENU", 100,690)
        if 100 <= mouseX <= 585 and 655 <= mouseY <= 695:
            fill(0,255,0)
            text("Click to go to MENU", 100, 690)


    # displays pause screen
    def game_pause(self):
        if self.play_background_effect.position() == self.play_background_effect.length():
            self.play_background_effect.rewind()
            self.play_background_effect.play()
        else:
            self.play_background_effect.play()

        image(self.pause_img,0,0)
        fill(255)
        text("Paused", 100, 200)
        textSize(15)
        text("Press P to continue",100,250)
        textSize(50)

        text("Click to go to MENU", 100,690)
        if 100 <= mouseX <= 585 and 655 <= mouseY <= 695:
            fill(0,255,0)
            text("Click to go to MENU", 100, 690)

    # main game functionalities
    def play(self):
        if self.play_background_effect.position() == self.play_background_effect.length():
            self.play_background_effect.rewind()
            self.play_background_effect.play()
        else:
            self.play_background_effect.play()

        # creating game background
        cnt = 5
        for img in self.bg_imgs:
            x = self.x//cnt
            # portion 2
            image(img,0,0, self.w-x%self.w,self.h,x%self.w,0,self.w,self.h)

            # portion 1
            image(img, self.w-x%self.w,0,x%self.w, self.h, 0, 0,x%self.w, self.h)

            cnt -= 1

        # removing platforms if out of screen
        if self.platforms[1].x-game.x < 0:
            del self.platforms[:]
            self.plat_cnt += 1
            for i in range(3):
                self.platforms.append(Platform((self.plat_cnt*self.w) + (480+i*300), 500-i*150, 200, 50))

            # creating new enemies as game progresses
            enemies = ['kisame','itachi','sasori']
            for i in range(5):
                self.enemies.append(Enemy((self.plat_cnt*self.w) +(600+i*300), 100, self.g, 80, 80, 4, random.choice(enemies),200,200))

            # removing excess enemies from game
            if len(self.enemies) >= 15:
                del self.enemies[:11]

        # creating platforms for when character goes back
        if self.platforms[1].x-game.x > self.w:
            del self.platforms[:]
            self.plat_cnt -= 1
            for i in range(3):
                self.platforms.append(Platform((self.plat_cnt*self.w) + (480+i*300), 500-i*150, 200, 50))

        # displaying platforms
        for p in self.platforms:
            p.display()

        # displaying enemies
        for e in self.enemies:
            e.display()

        # refilling health if condition is met
        if self.character.health_refill_flag:
            if self.character.health + 50 > 100:
                self.character.health = 100
            else:
                self.character.health += 50
            self.character.health_refill_flag = False
            self.health_replenish.rewind()
            self.health_replenish.play()

        # playing sound to indicate special attack is available
        if self.score > 0 and self.score % 3 == 0 and self.character.attack != 'special':
            if self.character.special_attack_sfx_flag:
                self.character.special_attack_sfx.rewind()
                self.character.special_attack_sfx.play()
                self.character.special_attack_sfx_flag = False
            self.character.special_attack = True


        # displaying character
        self.character.display()

        # displaying number of kills
        fill(255)
        textAlign(BASELINE)
        text("No. of kills: {}".format(self.score), 450, 50)



    # game display function
    def display(self):
        self.click_targets = []

        # keep this account marked "online" for friends, without doing it
        # every single frame (each call is a blocking HTTP request) and not
        # during an active PvP match (that loop is latency-sensitive).
        if api.token and self.state != "pvp_play" and millis() - self.last_heartbeat > 10000:
            self.last_heartbeat = millis()
            try:
                api.heartbeat()
            except Exception:
                pass

        # controls menu music
        if self.state in ("menu", "character screen", "login", "signup", "friends",
                           "challenge_wait", "pvp_character_select", "leaderboard", "instructions"):
            self.menu_music.play()
        else:
            self.menu_music.pause()

        # displaying screens for appropriate game states
        if self.state == "menu":
            self.menu()

        elif self.state == "login":
            self.auth_screen("login")

        elif self.state == "signup":
            self.auth_screen("signup")

        elif self.state == "character screen":
            self.character_screen()

        elif self.state == "play":
            self.play()

        elif self.state == "pause":
            self.game_pause()

        elif self.state == "game over":
            self.game_over()

        elif self.state == "leaderboard":
            self.leaderboard_display()

        elif self.state == "instructions":
            self.instructions_page()

        elif self.state == "friends":
            self.friends_screen()

        elif self.state == "challenge_wait":
            self.challenge_wait_screen()

        elif self.state == "pvp_character_select":
            self.pvp_character_select_screen()

        elif self.state == "pvp_play":
            self.pvp_play()

        elif self.state == "pvp_over":
            self.pvp_over_screen()


# game initialization
game = Game(1280,720,585)


def setup():

    # setting up game font and size
    menu_font = createFont("ApeMount-eZj0O.otf",30)
    textFont(menu_font, 50)
    background(255,255,255)
    size(game.w,game.h)

def draw():
    background(255,255,255)
    game.display()


# --- account / friends helper functions (used by mouseClicked/keyTyped) ---

def _clear_auth_fields():
    del game.username_input[:]
    del game.password_input[:]
    game.auth_error = ""
    game.active_field = "username"


def _submit_auth(mode):
    username = "".join(game.username_input).strip().lower()
    password = "".join(game.password_input)
    if not username or not password:
        game.auth_error = "Enter a username and password"
        return
    try:
        if mode == "login":
            api.login(username, password)
        else:
            if len(password) < 4:
                game.auth_error = "Password must be at least 4 characters"
                return
            api.signup(username, password)
    except ApiError as exc:
        game.auth_error = str(exc)
        return
    except Exception as exc:
        game.auth_error = "Could not reach server: {0}".format(exc)
        return

    game.current_player = api.username
    _clear_auth_fields()
    game.state = game.pending_destination
    if game.state == "character screen":
        game._setup_solo_arena()
    elif game.state == "friends":
        _refresh_friends()


def _refresh_friends():
    try:
        api.heartbeat()
        game.friends = api.list_friends()
        game.friend_requests = api.list_requests()
        game.incoming_challenges = api.poll_pending_challenges()
    except ApiError as exc:
        game.status_message = str(exc)
    except Exception as exc:
        game.status_message = "Could not reach server: {0}".format(exc)
    game.friends_loaded = True
    game.last_friends_poll = millis()


def _submit_friend_request():
    username = "".join(game.add_friend_input).strip().lower()
    del game.add_friend_input[:]
    if not username:
        return
    try:
        result = api.send_friend_request(username)
        game.status_message = result.get("message", "Friend request sent")
    except ApiError as exc:
        game.status_message = str(exc)
    except Exception as exc:
        game.status_message = "Could not reach server: {0}".format(exc)
    _refresh_friends()


def _dispatch_click_targets():
    for entry in game.click_targets:
        action, payload, label, x, y, size = entry
        if game._text_hit(label, x, y, size):
            return action, payload
    return None, None


# definition of action keys
def keyPressed():
    if game.state == "play" or game.state == "pvp_play":
        if keyCode == SHIFT:
            game.character.keyHandlers[SHIFT] = True
            if game.character.keyHandlers[RIGHT] == True:
                game.character.change_to_run()
        elif keyCode == LEFT:
            if not game.character.attacks[' ']:
                game.character.change_to_walk()
                if game.character.keyHandlers[SHIFT] == True:
                    game.character.change_to_run()
                elif game.character.keyHandlers[DOWN] == True:
                    game.character.change_to_crouch_walk()
                game.character.keyHandlers[LEFT] = True
        elif keyCode == RIGHT:
            if not game.character.attacks[' ']:
                game.character.change_to_walk()
                if game.character.keyHandlers[SHIFT] == True:
                    game.character.change_to_run()
                elif game.character.keyHandlers[DOWN] == True:
                    game.character.change_to_crouch_walk()
                game.character.keyHandlers[RIGHT] = True
        elif keyCode == DOWN:
            if not game.character.attacks[' ']:
                game.character.change_to_crouch()
                if game.character.keyHandlers[RIGHT] == True or game.character.keyHandlers[LEFT] == True:
                    game.character.change_to_crouch_walk()
                game.character.keyHandlers[DOWN] = True
        elif keyCode == UP:
            if not game.character.attacks[' ']:
                game.character.change_to_jump()
                game.character.keyHandlers[UP] = True
        elif key == 'p' and game.state == "play":
            game.state = "pause"
        elif key == "d":
            game.character.attacks['d'] = True
            game.character.change_to_attack("first")
            if game.state == "pvp_play":
                game.match_connection.send_state({"type":"attack","attack_type":"first","x":game.character.x,"y":game.character.y,"w":game.character.w,"h":game.character.h})
        elif key == "f":
            game.character.attacks['f'] = True
            game.character.change_to_attack("second")
            if game.state == "pvp_play":
                game.match_connection.send_state({"type":"attack","attack_type":"second","x":game.character.x,"y":game.character.y,"w":game.character.w,"h":game.character.h})
        elif key == "s":
            game.character.attacks['s'] = True
            game.character.change_to_attack("third")
            if game.state == "pvp_play":
                game.match_connection.send_state({"type":"attack","attack_type":"third","x":game.character.x,"y":game.character.y,"w":game.character.w,"h":game.character.h})
        elif key == " ":
            if not ((game.character.keyHandlers[RIGHT] or game.character.keyHandlers[LEFT]) and game.character.keyHandlers[SHIFT]):
                game.character.attacks[' '] = True
                game.character.change_to_attack("special")
                if game.state == "pvp_play":
                    game.match_connection.send_state({"type":"attack","attack_type":"special","x":game.character.x,"y":game.character.y,"w":game.character.w,"h":game.character.h})
    elif game.state == "pause":
        if key == 'p':
            game.state = "play"

def keyReleased():
    if game.state == "play" or game.state == "pvp_play":
        if keyCode == SHIFT:
            game.character.keyHandlers[SHIFT] = False
        if keyCode == LEFT:
            game.character.change_to_stance()
            game.character.keyHandlers[LEFT] = False
        elif keyCode == RIGHT:
            game.character.change_to_stance()
            game.character.keyHandlers[RIGHT] = False
        elif keyCode == DOWN:
            game.character.change_to_stance()
            game.character.keyHandlers[DOWN] = False
        elif keyCode == UP:
            game.character.change_to_stance()
            game.character.keyHandlers[UP] = False
        elif key == "d":
            game.character.attacks['d'] = False
            game.character.change_to_stance()
            game.character.attack_check = False
        elif key == "f":
            game.character.attacks['f'] = False
            game.character.change_to_stance()
            game.character.attack_check = False
        elif key == "s":
            game.character.attacks['s'] = False
            game.character.change_to_stance()
            game.character.attack_check = False
        elif key == ' ':
            game.character.special_attack = False
            game.rasengan.pause()
            game.chidori.pause()
            game.rasengan.rewind()
            game.chidori.rewind()
            if 'special attack' in game.character.image_name:
                if game.character.character_name == 'sakura':
                    game.character.y += 40
                elif game.character.character_name == 'naruto':
                    game.character.y += 80
            game.character.attacks[' '] = False
            game.character.change_to_stance()
            game.character.attack_check = False

# definition of mouse clicked events
def mouseClicked():
    action, payload = _dispatch_click_targets()

    if game.state == "menu":
        if action == "play_solo":
            game.selection_sound.rewind()
            game.selection_sound.play()
            if api.token:
                game._setup_solo_arena()
                game.state = "character screen"
            else:
                game.pending_destination = "character screen"
                game.state = "login"
        elif action == "play_vs_friend":
            game.selection_sound.rewind()
            game.selection_sound.play()
            if api.token:
                game.state = "friends"
                _refresh_friends()
            else:
                game.pending_destination = "friends"
                game.state = "login"
        elif action == "leaderboard":
            game.leaderboard_loaded = False
            game.state = "leaderboard"
        elif action == "instructions":
            game.state = "instructions"
        elif action == "exit":
            exit()

    elif game.state == "login" or game.state == "signup":
        mode = game.state
        if action == "submit_auth":
            _submit_auth(mode)
        elif action == "switch_auth":
            game.state = "signup" if mode == "login" else "login"
            game.auth_error = ""
        elif action == "back_to_menu":
            _clear_auth_fields()
            game.state = "menu"
        elif 300 <= mouseX <= 700 and 275 <= mouseY <= 315:
            game.active_field = "username"
        elif 300 <= mouseX <= 700 and 355 <= mouseY <= 395:
            game.active_field = "password"

    elif game.state == "character screen":
        if 0 <= mouseX <= 427:
            game.character_select("kakashi")
        elif 427 < mouseX <= 855:
            game.character_select("naruto")
        elif 855 < mouseX <= 1280:
            game.character_select("sakura")

    elif game.state == "friends":
        if action == "send_request":
            _submit_friend_request()
        elif action == "accept_request":
            try:
                api.accept_friend(payload)
                game.status_message = "You're now friends with {0}".format(payload)
            except Exception as exc:
                game.status_message = str(exc)
            _refresh_friends()
        elif action == "accept_challenge":
            challenger = None
            for ch in game.incoming_challenges:
                if ch["match_id"] == payload:
                    challenger = ch["challenger"]
            try:
                result = api.accept_challenge(payload)
                game.pvp_opponent_username = challenger
                game.pvp_role = "opponent"
                game._start_match(payload, result.get("relay_port"))
            except Exception as exc:
                game.status_message = str(exc)
        elif action == "decline_challenge":
            try:
                api.decline_challenge(payload)
            except Exception:
                pass
            _refresh_friends()
        elif action == "challenge":
            try:
                result = api.create_challenge(payload)
                game.outgoing_match_id = result["match_id"]
                game.pvp_opponent_username = payload
                game.pvp_role = "challenger"
                game.last_challenge_poll = 0
                game.status_message = ""
                game.state = "challenge_wait"
            except Exception as exc:
                game.status_message = str(exc)
        elif action == "back_to_menu":
            game.state = "menu"

    elif game.state == "challenge_wait":
        if action == "cancel_challenge":
            game.match_connection = None
            game.state = "friends"

    elif game.state == "pvp_character_select":
        if not game.local_selected and game.match_connection and game.match_connection.ready:
            if 0 <= mouseX <= 427:
                game.pvp_select_character("kakashi")
            elif 427 < mouseX <= 855:
                game.pvp_select_character("naruto")
            elif 855 < mouseX <= 1280:
                game.pvp_select_character("sakura")

    elif game.state == "pvp_play":
        if action == "forfeit_match":
            game.pvp_winner = game.pvp_opponent_username
            game.state = "pvp_over"

    elif game.state == "pvp_over":
        if action == "back_to_menu":
            game._end_match()

    elif game.state == "leaderboard":
        if 100 <= mouseX <= 585 and 655 <= mouseY <= 695:
            game.state = "menu"
    elif game.state == "pause":
        if 100 <= mouseX <= 585 and 655 <= mouseY <= 695:
            game.reset()
            game.state = "menu"
    elif game.state == "game over":
        if 140 <= mouseX <= 270 and 365 <= mouseY <= 400:
            game.reset()
    elif game.state == "instructions":
        if 100 <= mouseX <= 585 and 655 <= mouseY <= 695:
            game.state = "menu"

# handles text-entry inputs (login/signup fields, add-friend field)
def keyTyped():
    if game.state == "login" or game.state == "signup":
        if key == TAB:
            game.active_field = "password" if game.active_field == "username" else "username"
            return
        target = game.username_input if game.active_field == "username" else game.password_input
        if key == ENTER:
            _submit_auth(game.state)
        elif key == BACKSPACE:
            if len(target) > 0:
                del target[-1]
        elif key != ENTER and key != BACKSPACE:
            target.append(key)

    elif game.state == "friends":
        if key == ENTER:
            _submit_friend_request()
        elif key == BACKSPACE:
            if len(game.add_friend_input) > 0:
                del game.add_friend_input[-1]
        else:
            game.add_friend_input.append(key)
