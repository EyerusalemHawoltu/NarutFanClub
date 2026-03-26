add_library('minim')
import os, random

PATH = os.getcwd()
player = Minim(this)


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
        self.leaderboard = {}
        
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
        
       
        # intializing enemies
        enemies = ['kisame','itachi','sasori']
        self.enemies = []
        for i in range(5):
            self.enemies.append(Enemy(600+i*300, 100, self.g, 80, 80, 4, random.choice(enemies),200,200))
            
        # creating platforms
        self.platforms = []
        for i in range(3):
            self.platforms.append(Platform(480+i*300, 500-i*150, 200, 50))

    
    # sets up for a new game
    def reset(self):
        self.leaderboard[self.current_player] = self.score
        
        self.x = 0
        self.score = 0
        self.current_player = ''
        del self.platforms[:]
        del self.enemies[:]
        
        enemies = ['kisame','itachi','sasori']
        for i in range(5):
            self.enemies.append(Enemy(600+i*300, 100, self.g, 80, 80, 4, random.choice(enemies),200,200))
            
        for i in range(3):
            self.platforms.append(Platform(480+i*300, 500-i*150, 200, 50))
            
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
        self.leaderboard[self.current_player] = self.score
    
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
        textAlign(BASELINE)
        text("Play Game", 100, 300)
        text("Leaderboard", 100, 400)
        text("Instructions", 100, 500)
        text("Exit",100,600)
        if 100 <= mouseX <= 365 and 265 <= mouseY <= 300:
            fill(0,255,0)
            text("Play Game", 100, 300)
        elif 100 <= mouseX <= 460 and 365 <= mouseY <= 400:
            fill(0,255,0)
            text("Leaderboard", 100, 400)
        elif 100 <= mouseX <= 425 and 465 <= mouseY <= 500:
            fill(0,255,0)
            text("Instructions", 100, 500)
        elif 100 <= mouseX <= 210 and 570 <= mouseY <= 600:
            fill(0,255,0)
            text("Exit", 100, 600)
            
    # instantiating  game character
    def character_select(self, character):
        if character == "naruto":
            self.character = Player(0,525,self.g,60,60,6,"naruto")
        elif character == "kakashi":
            self.character = Player(0,505,self.g,60,80,6,"kakashi")
        elif character == "sakura":
            self.character = Player(0,505,self.g,60,80,5,"sakura")
        strokeWeight(1)
        self.state = "play"
            
    # displaying screen for character selection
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
    
    # displays screen for name entry
    def player_name_screen(self):
        fill(255)
        image(self.player_name_screen_img,0,0)
        textAlign(CENTER)
        text("Enter your name: ", 600,200)
        text("".join(player_name), 600, 400)
    
    # displays leaderboard
    def leaderboard_display(self):
        fill(255)
        image(self.leaderboard_img,0,0)
        textAlign(CENTER)
        text("LEADERBOARD",400,50)
        textAlign(BASELINE)
        text("NAME", 100,150)
        text("KILLS", 600, 150)
        cnt = 0
        for name in self.leaderboard:
            text("{0}. {1}".format(cnt+1, name), 50, 250+cnt*50)
            text("{0}".format(self.leaderboard[name]), 630, 250+cnt*50)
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
        # controls menu music
        if self.state == "menu" or self.state == "character screen" or self.state == "player name screen" or self.state == "leaderboard" or self.state == "instructions":
            self.menu_music.play()
        else:
            self.menu_music.pause()
        
        # displaying screens for appropriate game states    
        if self.state == "menu":
            self.menu()
            
        elif self.state == "character screen":
            self.character_screen()
            
        elif self.state == "player name screen":
            self.player_name_screen()
        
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


# game initialization
game = Game(1280,720,585)

# opening leaderboard file
input_file = open("leaderboard.txt", "r")

# loading leaderboard information
for data in input_file:
    data = data.strip().split(',')
    game.leaderboard[data[0]] = data[1]
    
input_file.close()

# variable for holding player name
player_name = []

def setup():
    
    # setting up game font and size
    menu_font = createFont("ApeMount-eZj0O.otf",30)
    textFont(menu_font, 50)
    background(255,255,255)
    size(game.w,game.h) 
    
def draw():
    background(255,255,255)
    game.display()
    

# definition of action keys    
def keyPressed():
    if game.state == "play":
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
        elif key == 'p':
            game.state = "pause"
        elif key == "d":
            game.character.attacks['d'] = True
            game.character.change_to_attack("first")
        elif key == "f":
            game.character.attacks['f'] = True
            game.character.change_to_attack("second")
        elif key == "s":
            game.character.attacks['s'] = True
            game.character.change_to_attack("third")
        elif key == " ":
            if not ((game.character.keyHandlers[RIGHT] or game.character.keyHandlers[LEFT]) and game.character.keyHandlers[SHIFT]):
                game.character.attacks[' '] = True
                game.character.change_to_attack("special")
    elif game.state == "pause":
        if key == 'p':
            game.state = "play"        
        
def keyReleased():
    if game.state == "play":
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
    if game.state == "menu":
        if 100 <= mouseX <= 365 and 265 <= mouseY <= 300:
            game.state = "player name screen"
            game.selection_sound.rewind()
            game.selection_sound.play()
        elif 100 <= mouseX <= 460 and 365 <= mouseY <= 400:
            game.state = "leaderboard"
        elif 100 <= mouseX <= 425 and 465 <= mouseY <= 500:
            game.state = "instructions"
        elif 100 <= mouseX <= 210 and 570 <= mouseY <= 600:
            output_file = open("leaderboard.txt", "w")
            for name in game.leaderboard:
                output_file.write("{0},{1}\n".format(name, game.leaderboard[name]))
            output_file.close()
            exit()
    elif game.state == "character screen":
        if 0 <= mouseX <= 427:
            game.character_select("kakashi")
        elif 427 < mouseX <= 855:
            game.character_select("naruto")
        elif 855 < mouseX <= 1280:
            game.character_select("sakura")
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
            
# handles player name inputs
def keyTyped():
    if game.state == "player name screen":
        if key == ENTER:
            game.leaderboard["".join(player_name)] = 0
            game.current_player = "".join(player_name)
            game.state = "character screen"
            del player_name[:]
        elif len(player_name) > 0 and key == BACKSPACE:
            del player_name[-1]
        elif len(player_name) == 0 and key == BACKSPACE:
            pass
        else:
            player_name.append(key.lower())
            

            
    
    
