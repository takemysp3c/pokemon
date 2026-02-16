import re
import requests
import csv
from collections import defaultdict
from typing import Dict, Optional
from urllib.parse import urlparse
from datetime import datetime
import os


class ShowdownBattleAnalyzer:
    """Fetch and analyze Pokemon Showdown battle replays with indirect damage tracking."""
    
    BASE_URL = "https://replay.pokemonshowdown.com"
    
    def __init__(self):
        self.kills_by_trainer = defaultdict(lambda: defaultdict(int))
        self.deaths_by_trainer = defaultdict(lambda: defaultdict(int))
        self.indirect_kills_by_trainer = defaultdict(lambda: defaultdict(int))
        self.current_active = {'player': None, 'opponent': None}
        self.battle_log = ""
        self.battle_info = {}
        self.player1 = None
        self.player2 = None
        self.player1_team = []
        self.player2_team = []
        self.faint_log = []
        self.winner = None
        self.loser = None
        
        self.last_damage_source = {'player': None, 'opponent': None}
        
        self.hazards = {
            'player_side': {'stealth_rock': None, 'spikes': None},
            'opponent_side': {'stealth_rock': None, 'spikes': None}
        }
        self.toxic_status = {'player': None, 'opponent': None}
        self.weather = {'current': None, 'set_by': None}
        self.leech_seed = {'player': None, 'opponent': None}
        self.burn_setters = {'player': None, 'opponent': None}
        
        self.pokemon_abilities = {}
        self.pokemon_items = {}
    
    @staticmethod
    def extract_replay_id(replay_url: str) -> str:
        """Extract replay ID from a Pokemon Showdown replay URL."""
        parsed = urlparse(replay_url)
        replay_id = parsed.path.strip('/')
        return replay_id
    
    def fetch_battle_log(self, replay_url: str) -> Optional[str]:
        """Fetch the battle log from a Pokemon Showdown replay URL."""
        if replay_url.startswith('http'):
            replay_id = self.extract_replay_id(replay_url)
        else:
            replay_id = replay_url
        
        log_url = f"{self.BASE_URL}/{replay_id}.log"
        
        try:
            print(f"Fetching battle log from: {log_url}")
            response = requests.get(log_url, timeout=10)
            
            if response.status_code == 200:
                self.battle_log = response.text
                self.battle_info['replay_id'] = replay_id
                self.battle_info['replay_url'] = f"{self.BASE_URL}/{replay_id}"
                self._extract_battle_info()
                print(f"✓ Successfully fetched battle log ({len(self.battle_log)} characters)")
                return self.battle_log
            else:
                print(f"✗ Failed to fetch battle log. Status code: {response.status_code}")
                return None
                
        except requests.exceptions.RequestException as e:
            print(f"✗ Error fetching battle log: {e}")
            return None
    
    def _extract_battle_info(self):
        """Extract battle metadata from the log (players, teams, etc)."""
        lines = self.battle_log.split('\n')
        i = 0
        
        while i < len(lines):
            line = lines[i].strip()
            
            # Find winner
            if line.startswith("maathijs kraan won") or "won the battle" in line:
                if "maathijs kraan" in line:
                    self.winner = self.player1 if self.player1 else "maathijs kraan"
                    self.loser = self.player2 if self.player2 else "opponent"
                else:
                    parts = line.split(" won")
                    if parts:
                        self.winner = parts[0].strip()
            
            # Find player names
            if "'s team:" in line:
                player_name = line.split("'s team:")[0].strip()
                
                if self.player1 is None:
                    self.player1 = player_name
                    i += 1
                    while i < len(lines):
                        team_line = lines[i].strip()
                        if ' / ' in team_line:
                            team_members = [p.strip().split('(')[0].strip() 
                                          for p in team_line.split(' / ')]
                            self.player1_team = team_members
                            break
                        elif team_line and "'" not in team_line and ":" not in team_line:
                            break
                        i += 1
                
                elif self.player2 is None:
                    self.player2 = player_name
                    i += 1
                    while i < len(lines):
                        team_line = lines[i].strip()
                        if ' / ' in team_line:
                            team_members = [p.strip().split('(')[0].strip() 
                                          for p in team_line.split(' / ')]
                            self.player2_team = team_members
                            break
                        elif team_line and "'" not in team_line and ":" not in team_line:
                            break
                        i += 1
            
            i += 1
        
        self.battle_info['player1'] = self.player1
        self.battle_info['player2'] = self.player2
        self.battle_info['player1_team'] = self.player1_team
        self.battle_info['player2_team'] = self.player2_team
        self.battle_info['winner'] = self.winner
        self.battle_info['loser'] = self.loser
        
        print(f"  Player 1: {self.player1} - Team: {self.player1_team}")
        print(f"  Player 2: {self.player2} - Team: {self.player2_team}")
        print(f"  Winner: {self.winner}")
    
    def _get_pokemon_trainer(self, pokemon_name: str) -> Optional[str]:
        """Determine which trainer a pokemon belongs to by checking both teams."""
        if not pokemon_name:
            return None
            
        pokemon_lower = pokemon_name.lower().replace('-', ' ').strip()
        
        for team_member in self.player1_team:
            team_member_lower = team_member.lower().replace('-', ' ').strip()
            if pokemon_lower == team_member_lower or pokemon_lower.split()[0] == team_member_lower.split()[0]:
                return self.player1
        
        for team_member in self.player2_team:
            team_member_lower = team_member.lower().replace('-', ' ').strip()
            if pokemon_lower == team_member_lower or pokemon_lower.split()[0] == team_member_lower.split()[0]:
                return self.player2
        
        return None
    
    def parse_kills(self, log_text: Optional[str] = None) -> Dict[str, Dict[str, int]]:
        """Parse the battle log and extract kill counts organized by trainer."""
        if log_text is None:
            log_text = self.battle_log
        
        if not log_text:
            print("✗ No battle log to parse")
            return {}
        
        self.kills_by_trainer = defaultdict(lambda: defaultdict(int))
        self.deaths_by_trainer = defaultdict(lambda: defaultdict(int))
        self.indirect_kills_by_trainer = defaultdict(lambda: defaultdict(int))
        self.current_active = {'player': None, 'opponent': None}
        self.faint_log = []
        self.last_damage_source = {'player': None, 'opponent': None}
        self.hazards = {
            'player_side': {'stealth_rock': None, 'spikes': None},
            'opponent_side': {'stealth_rock': None, 'spikes': None}
        }
        self.toxic_status = {'player': None, 'opponent': None}
        self.weather = {'current': None, 'set_by': None}
        self.leech_seed = {'player': None, 'opponent': None}
        self.burn_setters = {'player': None, 'opponent': None}
        self.pokemon_abilities = {}
        self.pokemon_items = {}
        
        lines = log_text.split('\n')
        
        for line in lines:
            self._process_line(line.strip())
        
        return {k: dict(v) for k, v in self.kills_by_trainer.items()}
    
    def _process_line(self, line: str):
        """Process a single line from the battle log."""
        if not line:
            return
        
        # === TRACK HAZARD REMOVAL ===
        if "Defog" in line or "defog" in line.lower():
            if " used " in line:
                if "The opposing" in line:
                    self.hazards['player_side']['stealth_rock'] = None
                    self.hazards['player_side']['spikes'] = None
                else:
                    self.hazards['opponent_side']['stealth_rock'] = None
                    self.hazards['opponent_side']['spikes'] = None
        
        if "Rapid Spin" in line or "rapid spin" in line.lower():
            if " used " in line:
                if "The opposing" in line:
                    self.hazards['opponent_side']['stealth_rock'] = None
                    self.hazards['opponent_side']['spikes'] = None
                else:
                    self.hazards['player_side']['stealth_rock'] = None
                    self.hazards['player_side']['spikes'] = None
        
        if "Mortal Spin" in line or "mortal spin" in line.lower():
            if " used " in line:
                if "The opposing" in line:
                    self.hazards['opponent_side']['stealth_rock'] = None
                    self.hazards['opponent_side']['spikes'] = None
                else:
                    self.hazards['player_side']['stealth_rock'] = None
                    self.hazards['player_side']['spikes'] = None
        
        # === TRACK WEATHER ===
        weather_patterns = {
            'Sandstorm': 'sandstorm',
            'Hail': 'hail',
        }
        
        for weather_keyword, weather_type in weather_patterns.items():
            if weather_keyword in line and ("started" in line.lower() or "began" in line.lower()):
                self.weather['current'] = weather_type
                if "The opposing" in line:
                    self.weather['set_by'] = self.player2
                else:
                    self.weather['set_by'] = self.player1
        
        # === TRACK HAZARDS ===
        if "Stealth Rock" in line and "Pointed stones float" in line:
            if " used " in line:
                if "The opposing" in line:
                    self.hazards['player_side']['stealth_rock'] = self.player2
                else:
                    self.hazards['opponent_side']['stealth_rock'] = self.player1
        
        if "Spikes" in line and "scattered" in line.lower():
            if " used " in line:
                if "The opposing" in line:
                    self.hazards['player_side']['spikes'] = self.player2
                else:
                    self.hazards['opponent_side']['spikes'] = self.player1
        
        # === TRACK TOXIC STATUS ===
        if "was badly poisoned" in line:
            if "The opposing" in line:
                self.toxic_status['opponent'] = {'setter': self.player1}
            else:
                self.toxic_status['player'] = {'setter': self.player2}
        
        # === TRACK LEECH SEED ===
        if "leech seed" in line.lower() and "seeded" in line.lower():
            if "The opposing" in line:
                self.leech_seed['opponent'] = self.player1
            else:
                self.leech_seed['player'] = self.player2
        
        # === TRACK BURN STATUS ===
        if "was burned" in line:
            if "The opposing" in line:
                self.burn_setters['opponent'] = self.player1
            else:
                self.burn_setters['player'] = self.player2
        
        # === TRACK DAMAGE SOURCES ===
        if "Pointed stones dug into" in line:
            if "The opposing" in line:
                setter = self.hazards['opponent_side']['stealth_rock']
                if setter:
                    self.last_damage_source['opponent'] = ('stealth_rock', setter)
            else:
                setter = self.hazards['player_side']['stealth_rock']
                if setter:
                    self.last_damage_source['player'] = ('stealth_rock', setter)
        
        if "hurt by the spikes" in line.lower():
            if "The opposing" in line:
                setter = self.hazards['opponent_side']['spikes']
                if setter:
                    self.last_damage_source['opponent'] = ('spikes', setter)
            else:
                setter = self.hazards['player_side']['spikes']
                if setter:
                    self.last_damage_source['player'] = ('spikes', setter)
        
        if "hurt by sandstorm" in line.lower() or "hurt by hail" in line.lower():
            weather_type = 'sandstorm' if 'sandstorm' in line.lower() else 'hail'
            if self.weather['set_by']:
                if "The opposing" in line:
                    self.last_damage_source['opponent'] = (weather_type, self.weather['set_by'])
                else:
                    self.last_damage_source['player'] = (weather_type, self.weather['set_by'])
        
        if "leech seed" in line.lower() and "sapped" in line.lower():
            if "The opposing" in line and self.leech_seed['opponent']:
                self.last_damage_source['opponent'] = ('leech_seed', self.leech_seed['opponent'])
            elif not "The opposing" in line and self.leech_seed['player']:
                self.last_damage_source['player'] = ('leech_seed', self.leech_seed['player'])
        
        if "was hurt by poison" in line or "hurt by its poison" in line:
            if "The opposing" in line and self.toxic_status['opponent']:
                self.last_damage_source['opponent'] = ('toxic', self.toxic_status['opponent']['setter'])
            elif not "The opposing" in line and self.toxic_status['player']:
                self.last_damage_source['player'] = ('toxic', self.toxic_status['player']['setter'])
        
        if "hurt by its burn" in line:
            if "The opposing" in line and self.burn_setters['opponent']:
                self.last_damage_source['opponent'] = ('burn', self.burn_setters['opponent'])
            elif not "The opposing" in line and self.burn_setters['player']:
                self.last_damage_source['player'] = ('burn', self.burn_setters['player'])
        
        if " used " in line and " fainted!" not in line:
            match = re.match(r"(?:The opposing\s+)?(.+?)\s+used\s+(.+?)!", line)
            if match:
                if "The opposing" in line:
                    self.last_damage_source['opponent'] = None
                else:
                    self.last_damage_source['player'] = None
        
        # === TRACK ACTIVE POKEMON ===
        sent_out_match = re.match(r"(.+?)\s+sent out\s+(.+?)(?:\s+\(|!)", line)
        if sent_out_match:
            pokemon_full = sent_out_match.group(2).strip()
            pokemon_name = pokemon_full.split('(')[0].strip()
            
            if "The opposing" in line:
                self.current_active['opponent'] = pokemon_name
            else:
                self.current_active['player'] = pokemon_name
            return
        
        go_match = re.match(r"Go!\s+(.+?)(?:\s+\(|!)", line)
        if go_match:
            pokemon_name = go_match.group(1).strip()
            self.current_active['player'] = pokemon_name
            return
        
        # === TRACK FAINTS ===
        if " fainted!" in line and not line.startswith("The opposing"):
            faint_match = re.match(r"(.+?)\s+fainted!", line)
            if faint_match:
                fainted_pokemon = faint_match.group(1).strip()
                fainted_trainer = self._get_pokemon_trainer(fainted_pokemon)
                
                if fainted_trainer:
                    self.deaths_by_trainer[fainted_trainer][fainted_pokemon] += 1
                
                if self.last_damage_source['player']:
                    kill_source, kill_credit_trainer = self.last_damage_source['player']
                    self.indirect_kills_by_trainer[kill_credit_trainer][kill_source] += 1
                    self.last_damage_source['player'] = None
                else:
                    killer = self.current_active['opponent']
                    if killer:
                        killer_trainer = self._get_pokemon_trainer(killer)
                        if killer_trainer:
                            self.kills_by_trainer[killer_trainer][killer] += 1
            return
        
        if "The opposing" in line and " fainted!" in line:
            faint_match = re.match(r"The opposing\s+(.+?)\s+fainted!", line)
            if faint_match:
                fainted_pokemon = faint_match.group(1).strip()
                fainted_trainer = self._get_pokemon_trainer(fainted_pokemon)
                
                if fainted_trainer:
                    self.deaths_by_trainer[fainted_trainer][fainted_pokemon] += 1
                
                if self.last_damage_source['opponent']:
                    kill_source, kill_credit_trainer = self.last_damage_source['opponent']
                    self.indirect_kills_by_trainer[kill_credit_trainer][kill_source] += 1
                    self.last_damage_source['opponent'] = None
                else:
                    killer = self.current_active['player']
                    if killer:
                        killer_trainer = self._get_pokemon_trainer(killer)
                        if killer_trainer:
                            self.kills_by_trainer[killer_trainer][killer] += 1
            return
    
    def get_summary(self) -> str:
        """Return a formatted summary with kills and deaths."""
        if not self.kills_by_trainer and not self.deaths_by_trainer:
            return "No battle data recorded."
        
        result = "\n" + "=" * 80 + "\n"
        result += "POKEMON SHOWDOWN BATTLE ANALYSIS\n"
        result += "=" * 80 + "\n"
        result += f"Battle: {self.battle_info.get('replay_url', 'N/A')}\n"
        result += f"Winner: {self.winner}\n"
        result += "=" * 80 + "\n"
        
        all_trainers = set(list(self.kills_by_trainer.keys()) + list(self.deaths_by_trainer.keys()))
        
        for trainer in sorted(all_trainers):
            pokemon_kills = self.kills_by_trainer.get(trainer, {})
            pokemon_deaths = self.deaths_by_trainer.get(trainer, {})
            all_pokemon = set(list(pokemon_kills.keys()) + list(pokemon_deaths.keys()))
            
            result += f"\n{trainer}:\n"
            result += "-" * 80 + "\n"
            
            for pokemon in sorted(all_pokemon):
                kills = pokemon_kills.get(pokemon, 0)
                deaths = pokemon_deaths.get(pokemon, 0)
                result += f"  {pokemon:25} │ {kills}|{deaths}\n"
        
        result += "\n" + "=" * 80 + "\n"
        return result
    
    def save_to_csv(self, filename: Optional[str] = None) -> str:
        """Save battle results to CSV - one file with both players' data."""
        if filename is None:
            replay_id = self.battle_info.get('replay_id', 'battle')
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"battle_{replay_id}_{timestamp}.csv"
        
        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.writer(csvfile)
            
            # Write header info
            writer.writerow(['Battle ID', self.battle_info.get('replay_id', 'N/A')])
            writer.writerow(['Date', datetime.now().strftime("%Y-%m-%d")])
            writer.writerow(['Replay URL', self.battle_info.get('replay_url', 'N/A')])
            writer.writerow(['Winner', self.winner])
            writer.writerow([])
            
            # Write results by trainer
            all_trainers = sorted(set(list(self.kills_by_trainer.keys()) + list(self.deaths_by_trainer.keys())))
            
            for trainer in all_trainers:
                pokemon_kills = self.kills_by_trainer.get(trainer, {})
                pokemon_deaths = self.deaths_by_trainer.get(trainer, {})
                all_pokemon = set(list(pokemon_kills.keys()) + list(pokemon_deaths.keys()))
                
                # Trainer section
                writer.writerow([f"Player: {trainer}"])
                writer.writerow(['Pokemon', 'Kills', 'Deaths', 'K|D'])
                
                for pokemon in sorted(all_pokemon):
                    kills = pokemon_kills.get(pokemon, 0)
                    deaths = pokemon_deaths.get(pokemon, 0)
                    kd_ratio = f"{kills}|{deaths}"
                    writer.writerow([pokemon, kills, deaths, kd_ratio])
                
                writer.writerow([])  # Blank line between trainers
        
        print(f"✓ CSV file saved: {filename}")
        return filename


# Example usage
if __name__ == "__main__":
    analyzer = ShowdownBattleAnalyzer()
    
    replay_url = "https://replay.pokemonshowdown.com/gen9natdexdraft-2540914712"
    
    if analyzer.fetch_battle_log(replay_url):
        analyzer.parse_kills()
        print(analyzer.get_summary())
        csv_file = analyzer.save_to_csv()
        print(f"\nCSV saved to: {csv_file}")
